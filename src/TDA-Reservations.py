"""Reconcile SCO inventory reservations with undelivered sales demand.

Call inside a transaction after acquiring the reservation control row lock.
"""
from decimal import Decimal
import importlib.util
import json
import uuid
import iris


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


def _module(name, filename):
    spec = importlib.util.spec_from_file_location(name, '/opt/tda-python/' + filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def physical_snapshot():
    stocks = query('SELECT uid,productId,quantity,locationNumber,status FROM SC_Data.ProductInventory')
    blocked = {row[0] for row in query('SELECT InventoryID FROM SC_Data.TDAInventoryBlock WHERE Active=1')}
    storage_cells = {row[0] for row in query("SELECT ID FROM SC_Data.TDAStorageCell WHERE AreaID IN ('A','B')")}
    result = {}
    for uid, product, quantity, cell, status in stocks:
        if uid not in blocked and cell in storage_cells and status in (None, ''):
            result[product] = result.get(product, Decimal(0)) + Decimal(str(quantity or 0))
    return result


def reconcile(previous_physical=None):
    # One row serializes all callers that follow this protocol, even for empty stock.
    if not query('SELECT ID FROM SC_Data.TDAReservationControl WHERE ID=?', 'GLOBAL'):
        query('INSERT INTO SC_Data.TDAReservationControl (ID,Revision) VALUES (?,0)', 'GLOBAL')
    query('UPDATE SC_Data.TDAReservationControl SET Revision=Revision+1 WHERE ID=?', 'GLOBAL')
    # PickupEpoch is currently a scoring confirmation only: no physical goods
    # have left and no SCO shipment was recorded. Do not release that demand.
    orders = query("SELECT l.uid,l.productId,l.quantity,l.unitOfMeasure,o.uid FROM SC_Data.SalesOrderLine l JOIN SC_Data.SalesOrder o ON o.uid=l.salesOrderId WHERE UPPER(o.orderStatus) IN ('OPEN','PARTIALSHIP')")
    if any(str(row[3] or '').upper() != 'EACH' for row in orders):
        raise ValueError('Cannot reconcile non-EACH order units')
    shipments = query("SELECT l.salesOrderLineId,l.quantityShipped FROM SC_Data.SalesShipmentLine l JOIN SC_Data.SalesShipment s ON s.uid=l.salesShipmentId WHERE UPPER(s.status) IN ('SHIPPED','DELIVERED') AND l.salesOrderLineId IS NOT NULL")
    lines = [{'id': row[0], 'productId': row[1], 'quantity': row[2]} for row in orders]
    order_for_line = {str(row[0]): str(row[4]) for row in orders}
    shipped = [{'salesOrderLineId': row[0], 'quantity': row[1]} for row in shipments]
    outstanding = _module('tda_reservation_rules', 'TDA-ReservationRules.py').outstanding_lines(lines, shipped, include_ids=True)
    # Read game metadata in batches: an imported warehouse can contain hundreds
    # of outstanding lines, and one SQL round trip per line stalls the clock.
    snapshots = {str(uid): str(payload) for uid, payload in query("SELECT ID,Payload FROM SC_Data.TDASimulationEvent WHERE EventType='ORDER_COMPONENTS' AND Status='SNAPSHOT'")}
    game_orders = {str(uid): str(run) for uid, run in query('SELECT ID,RunID FROM SC_Data.TDAGameOrder')}
    policies = {str(row[0]) for row in query("SELECT ID FROM SC_Data.TDASimulationEvent WHERE EventType='ORDER_COMPONENT_POLICY' AND Status='ACTIVE'")}
    components = _module('tda_order_components', 'TDA-OrderComponents.py')
    cache = {}
    def bom(product):
        if product not in cache:
            cache[product] = query('SELECT itemId,quantity,unitOfMeasure,isAlternate FROM SC_Data.BOM WHERE productId=?', product)
        return cache[product]
    needed = {}
    for line in outstanding:
        snapshot_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-order-components:' + str(line['id'])).hex
        frozen = snapshots.get(snapshot_id)
        if frozen is not None:
            snapshot = json.loads(frozen)
            if snapshot.get('lineId') != line['id'] or snapshot.get('orderId') != order_for_line[str(line['id'])]:
                raise ValueError('Invalid order component snapshot')
            requirements = snapshot['componentsPerUnit']
            multiplier = Decimal(line['quantity'])
        else:
            game = game_orders.get(order_for_line[str(line['id'])])
            if game:
                policy_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-order-component-policy:' + game).hex
                if policy_id in policies:
                    raise ValueError('A game order is missing its component snapshot')
            # Legacy SCO orders have no saved BOM; their historical components
            # cannot be reconstructed, so they continue to use current references.
            requirements = components.required_items([line], bom)
            multiplier = Decimal(1)
        for item in requirements:
            if item['unit'] != 'EACH':
                raise ValueError('Cannot reconcile non-EACH BOM units')
            amount = Decimal(str(item['quantity'])) * multiplier
            if not amount.is_finite() or amount <= 0:
                raise ValueError('Invalid order component quantity')
            product = item['productId']
            needed[product] = needed.get(product, Decimal(0)) + amount
    stocks = query('SELECT uid,productId,siteLocationId,quantity,quantityReserved,quantityUom,locationNumber,status,quantityReservedUom FROM SC_Data.ProductInventory ORDER BY productId,uid')
    blocked = {row[0] for row in query('SELECT InventoryID FROM SC_Data.TDAInventoryBlock WHERE Active=1')}
    storage_cells = {row[0] for row in query("SELECT ID FROM SC_Data.TDAStorageCell WHERE AreaID IN ('A','B')")}
    sites = {str(row[2]) for row in stocks if row[2]}
    if len(sites) != 1:
        raise ValueError('A single warehouse location is required for reservation reconciliation')
    site = next(iter(sites))
    by_product = {}
    for row in stocks:
        if str(row[5] or '').upper() != 'EACH':
            raise ValueError('Cannot reconcile non-EACH inventory units')
        by_product.setdefault(row[1], []).append(row)
    shortage_history, shortage_pending = set(), set()
    for product, communicated in query("SELECT ProductID,CommunicatedAt FROM SC_Data.TDAAlert WHERE AlertType='STOCK_SHORTAGE'"):
        shortage_history.add(str(product))
        if communicated in (None, ''):
            shortage_pending.add(str(product))
    for product in sorted(set(by_product) | set(needed)):
        rows = by_product.get(product, [])
        wanted = needed.get(product, Decimal(0))
        physical = sum((Decimal(str(row[3] or 0)) for row in rows if row[0] not in blocked and row[6] in storage_cells and row[7] in (None, '')), Decimal(0))
        previous = sum((Decimal(str(row[4] or 0)) for row in rows), Decimal(0))
        if not rows:
            inventory_id = 'TDA-RES-' + uuid.uuid4().hex
            query('INSERT INTO SC_Data.ProductInventory (uid,productId,siteLocationId,quantity,quantityUom,quantityReserved,quantityReservedUom) VALUES (?,?,?,0,?,?,?)', inventory_id, product, site, 'EACH', str(wanted), 'EACH')
        else:
            for index, row in enumerate(rows):
                target = wanted if index == 0 else Decimal(0)
                if Decimal(str(row[4] or 0)) != target or str(row[8] or '').upper() != 'EACH':
                    query('UPDATE SC_Data.ProductInventory SET quantityReserved=?,quantityReservedUom=? WHERE uid=?', str(target), 'EACH', row[0])
        balance = physical - wanted
        old_physical = physical if previous_physical is None else previous_physical.get(product, physical)
        old_balance = old_physical - previous
        if balance < 0:
            if str(product) not in shortage_pending and (old_balance >= 0 or balance < old_balance or str(product) not in shortage_history):
                message = ('Stock shortage for ' + str(product) + ': physical A+B=' + str(physical)
                           + ', sold and undelivered=' + str(wanted) + ', balance=' + str(balance) + '.')
                query('INSERT INTO SC_Data.TDAAlert (ID,AlertType,ProductID,Message,CreatedAt) VALUES (?,?,?,?,CURRENT_TIMESTAMP)', uuid.uuid4().hex, 'STOCK_SHORTAGE', product, message)
    return len(needed)


def reconcile_request():
    import json
    iris.sql.exec('START TRANSACTION')
    try:
        count = reconcile()
        iris.sql.exec('COMMIT')
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise
    return json.dumps({'http_status': 200, 'productsWithDemand': count})
