"""Allocate each sold order line to a physical package and schedule preparation."""
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_UP
import importlib.util
import json
import time
import uuid
import iris


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


def uid(prefix, value):
    return uuid.uuid5(uuid.NAMESPACE_URL, prefix + str(value)).hex


def list_packages(run_id):
    if not query('SELECT ID FROM SC_Data.TDAGameRun WHERE ID=?', run_id):
        return {'http_status': 404, 'error': 'Game run not found'}
    rows = query('SELECT ID,OrderID,SalesOrderLineID,SoldQuantity,Status,WeightKg,CAST(CreatedAt AS VARCHAR(40)),CAST(ReadyAt AS VARCHAR(40)),CAST(PickedUpAt AS VARCHAR(40)),ShipmentID FROM SC_Data.TDAOrderPackage WHERE RunID=? ORDER BY CreatedAt,ID', run_id)
    result = []
    for package, order, sales_line, sold_quantity, status, weight, created, ready, picked, shipment in rows:
        contents = query('SELECT SalesOrderLineID,InventoryID,ProductID,Quantity,UnitWeightKg,UnitPrice,Currency FROM SC_Data.TDAOrderPackageItem WHERE PackageID=? ORDER BY SalesOrderLineID,ProductID,InventoryID', package)
        result.append({'packageId': str(package), 'orderId': str(order), 'salesOrderLineId': sales_line or None, 'soldQuantity': str(sold_quantity) if sold_quantity not in (None, '') else None, 'status': str(status), 'weightKg': str(weight),
                       'createdAt': str(created), 'readyAt': str(ready) if ready else None,
                       'pickedUpAt': str(picked) if picked else None, 'shipmentId': shipment or None,
                       'items': [{'salesOrderLineId': str(line), 'inventoryId': str(inventory), 'productId': str(product),
                                  'quantity': str(quantity), 'unitWeightKg': str(unit_weight), 'unitPrice': str(price), 'currency': str(currency)}
                                 for line, inventory, product, quantity, unit_weight, price, currency in contents]})
    return {'http_status': 200, 'runId': run_id, 'packages': result}


def process(run_id):
    iris.sql.exec('START TRANSACTION')
    try:
        query('UPDATE SC_Data.TDAGameRun SET GameID=GameID WHERE ID=?', run_id)
        runs = query('SELECT StartedEpoch,DurationSeconds,HourSeconds FROM SC_Data.TDAGameRun WHERE ID=?', run_id)
        if not runs:
            iris.sql.exec('ROLLBACK')
            return {'http_status': 404, 'error': 'Game run not found'}
        start, duration, speed = map(float, runs[0])
        now = time.time()
        if not start <= now <= start + duration:
            iris.sql.exec('ROLLBACK')
            return {'http_status': 409, 'error': 'Game is not active'}
        simulated = datetime.fromtimestamp(start) + timedelta(hours=(now-start)/speed)
        stamp, as_of = simulated.strftime('%Y-%m-%d %H:%M:%S.%f'), simulated.date()
        query("UPDATE SC_Data.TDAReservationControl SET Revision=Revision+1 WHERE ID='GLOBAL'")
        blocked = {str(row[0]) for row in query('SELECT InventoryID FROM SC_Data.TDAInventoryBlock WHERE Active=1')}
        held = {}
        for stock, quantity in query("SELECT i.InventoryID,i.Quantity FROM SC_Data.TDAOrderPackageItem i JOIN SC_Data.TDAOrderPackage p ON p.ID=i.PackageID WHERE p.Status IN ('PREPARING','READY')"):
            held[str(stock)] = held.get(str(stock), Decimal(0)) + Decimal(str(quantity))
        # Do not mark a prepared package ready if its allocated stock is no longer eligible.
        ready = query("SELECT p.ID,p.OrderID FROM SC_Data.TDAOrderPackage p JOIN SC_Data.TDAWarehouseTask t ON t.RunID=p.RunID AND t.TaskType='PREPARATION' AND (t.SourceID=p.ID OR (p.SalesOrderLineID IS NULL AND t.SourceID=p.OrderID)) WHERE p.RunID=? AND p.Status='PREPARING' AND t.Status='WORK_DONE' ORDER BY p.CreatedAt,p.ID", run_id)
        completed_packages = []
        for package, order in ready:
            items = query('SELECT i.InventoryID,s.quantity,CAST(s.expirationDate AS VARCHAR(32)),s.status,c.AreaID,i.Quantity FROM SC_Data.TDAOrderPackageItem i LEFT JOIN SC_Data.ProductInventory s ON s.uid=i.InventoryID LEFT JOIN SC_Data.TDAStorageCell c ON c.ID=s.locationNumber WHERE i.PackageID=?', package)
            if not items or any(str(stock) in blocked or qty in (None, '') or Decimal(str(qty)) < held.get(str(stock), Decimal(0)) or not expiry or datetime.fromisoformat(str(expiry)).date() < as_of or status not in (None, '') or area not in ('A','B') for stock, qty, expiry, status, area, allocated in items):
                continue
            storage_spec = importlib.util.spec_from_file_location('tda_storage', '/opt/tda-python/TDA-StorageCosts.py')
            storage = importlib.util.module_from_spec(storage_spec)
            storage_spec.loader.exec_module(storage)
            for stock, _, _, _, _, allocated in items:
                storage.close(run_id, stock, allocated, stamp, 'PREPARATION', package)
            query("UPDATE SC_Data.TDAOrderPackage SET Status='READY',ReadyAt=CAST(? AS TIMESTAMP) WHERE ID=?", stamp, package)
            completed_packages.append((str(package), str(order)))
        if completed_packages:
            iris.sql.exec('COMMIT')
            return {'http_status': 200, 'processed': len(completed_packages), 'stage': 'READY', 'packageId': completed_packages[0][0], 'orderId': completed_packages[0][1], 'packageIds': [item[0] for item in completed_packages]}
        lines = query("SELECT g.ID,CAST(o.orderPlacedDate AS VARCHAR(32)),l.uid,l.productId,l.quantity,l.unitOfMeasure FROM SC_Data.TDAGameOrder g JOIN SC_Data.SalesOrder o ON o.uid=g.ID JOIN SC_Data.SalesOrderLine l ON l.salesOrderId=o.uid WHERE g.RunID=? AND UPPER(o.orderStatus) IN ('OPEN','PARTIALSHIP') ORDER BY o.orderPlacedDate,g.ID,l.lineNumber,l.uid", run_id)
        for order, placed, line, sold_product, quantity, unit in lines:
            if not placed or datetime.fromisoformat(str(placed)) > simulated:
                continue
            if query("SELECT ID FROM SC_Data.TDAOrderPackage WHERE RunID=? AND Status IN ('PREPARING','READY') AND (SalesOrderLineID=? OR (OrderID=? AND SalesOrderLineID IS NULL))", run_id, line, order):
                continue
            sent_rows = query("SELECT sl.quantityShipped FROM SC_Data.SalesShipmentLine sl JOIN SC_Data.SalesShipment s ON s.uid=sl.salesShipmentId WHERE sl.salesOrderLineId=? AND UPPER(s.status) IN ('SHIPPED','DELIVERED')", line)
            sent = sum((Decimal(str(row[0])) for row in sent_rows), Decimal(0))
            quantity = Decimal(str(quantity)) - sent
            if quantity < 0:
                raise ValueError('Shipped quantity exceeds the order line')
            if quantity == 0:
                continue
            snapshot = query("SELECT Payload FROM SC_Data.TDASimulationEvent WHERE ID=? AND RunID=? AND EventType='ORDER_COMPONENTS' AND Status='SNAPSHOT'", uid('tda-order-components:', line), run_id)
            if not snapshot or str(unit).upper() != 'EACH':
                continue
            frozen = json.loads(str(snapshot[0][0]))
            if frozen.get('lineId') != line or frozen.get('orderId') != order:
                raise ValueError('Order component snapshot does not match the sales line')
            requests = []
            for item in frozen['componentsPerUnit']:
                need = quantity * Decimal(str(item['quantity']))
                if item['unit'] != 'EACH' or not need.is_finite() or need <= 0 or need.normalize().as_tuple().exponent < -3:
                    raise ValueError('Invalid physical component requirement')
                requests.append((str(line), str(item['productId']), need))
            incomplete = False
            working = dict(held)
            picked = []
            for line, product, need in requests:
                if query('SELECT uid FROM SC_Data.StockReservation WHERE productId=?', product):
                    incomplete = True
                    break
                rows = query("SELECT i.uid,i.quantity,i.quantityUom,CAST(i.expirationDate AS VARCHAR(32)),CAST(i.storageDate AS VARCHAR(32)),i.status,i.lotNumber,p.UnitWeightKg,p.UnitPrice,p.Currency FROM SC_Data.ProductInventory i JOIN SC_Data.TDAStorageCell c ON c.ID=i.locationNumber LEFT JOIN SC_Data.TDAInventoryProvenance p ON p.InventoryID=i.uid WHERE i.productId=? AND c.AreaID IN ('A','B') AND i.quantity>0", product)
                candidates = []
                for stock, qty, unit, expiry, stored, status, lot, weight, price, currency in rows:
                    available = Decimal(str(qty)) - working.get(str(stock), Decimal(0))
                    if str(stock) in blocked or not expiry or status not in (None, '') or available <= 0:
                        continue
                    expiration = datetime.fromisoformat(str(expiry)).date()
                    if expiration < as_of:
                        continue
                    candidates.append((expiration, str(stored or ''), str(stock), available, unit, lot, weight, price, currency))
                for expiration in {row[0] for row in candidates}:
                    tied = [row for row in candidates if row[0] == expiration]
                    if len(tied) > 1 and any(not row[1] for row in tied):
                        incomplete = True
                        break
                if incomplete:
                    break
                for expiration, stored, stock, available, unit, lot, weight, price, currency in sorted(candidates):
                    if str(unit).upper() != 'EACH' or not lot or weight in (None, '') or price in (None, '') or currency != 'USD':
                        incomplete = True
                        break
                    weight, price = Decimal(str(weight)), Decimal(str(price))
                    if not weight.is_finite() or weight <= 0 or not price.is_finite() or price < 0:
                        incomplete = True
                        break
                    take = min(need, available)
                    picked.append({'line': line, 'stock': stock, 'product': product, 'quantity': take, 'weight': weight, 'price': price, 'currency': currency})
                    working[stock] = working.get(stock, Decimal(0)) + take
                    need -= take
                    if need == 0:
                        break
                if incomplete or need > 0:
                    incomplete = True
                    break
            if incomplete or not picked:
                continue
            total_weight = sum((item['quantity'] * item['weight'] for item in picked), Decimal(0)).quantize(Decimal('.001'), rounding=ROUND_UP)
            if total_weight <= 0 or total_weight >= Decimal('1000000000000000'):
                raise ValueError('Package weight is out of range')
            package_id = uuid.uuid4().hex
            query('INSERT INTO SC_Data.TDAOrderPackage (ID,RunID,OrderID,SalesOrderLineID,SoldQuantity,Status,WeightKg,CreatedAt) VALUES (?,?,?,?,?,?,?,CAST(? AS TIMESTAMP))', package_id, run_id, order, line, str(quantity), 'PREPARING', str(total_weight), stamp)
            for item in picked:
                item_id = uid('tda-package-item:', package_id + ':' + item['line'] + ':' + item['stock'] + ':' + item['product'])
                query('INSERT INTO SC_Data.TDAOrderPackageItem (ID,PackageID,SalesOrderLineID,InventoryID,ProductID,Quantity,UnitWeightKg,UnitPrice,Currency) VALUES (?,?,?,?,?,?,?,?,?)', item_id, package_id, item['line'], item['stock'], item['product'], str(item['quantity']), str(item['weight']), str(item['price']), item['currency'])
            task_id = uid('tda-auto-preparation:', package_id)
            query('INSERT INTO SC_Data.TDAWarehouseTask (ID,RunID,RequestID,TaskType,SourceID,WeightKg,CompletedKg,ProgressFine,Status,CreatedAt) VALUES (?,?,?,?,?,?,0,0,?,CAST(? AS TIMESTAMP))', task_id, run_id, 'auto-' + task_id, 'PREPARATION', package_id, str(total_weight), 'WAITING', stamp)
            iris.sql.exec('COMMIT')
            return {'http_status': 200, 'processed': 1, 'stage': 'PREPARING', 'orderId': str(order), 'packageId': package_id, 'taskId': task_id, 'weightKg': str(total_weight)}
        iris.sql.exec('COMMIT')
        return {'http_status': 200, 'processed': 0}
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise
