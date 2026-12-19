"""Read-only warehouse queries over the SCO inventory snapshot."""
from datetime import date, datetime
import json
import iris


def reference(resource):
    queries = {
        'areas': ('SELECT ID, Name, AreaType FROM SC_Data.TDAWarehouseArea ORDER BY ID', ('id', 'name', 'areaType')),
        'cells': ('SELECT ID, AreaID, CellNumber FROM SC_Data.TDAStorageCell ORDER BY AreaID, CellNumber', ('id', 'areaId', 'cellNumber')),
        'receipt-statuses': ('SELECT Code, Label FROM SC_Data.TDAReceiptStatus ORDER BY Code', ('code', 'label')),
        'item-conditions': ('SELECT Code, Label FROM SC_Data.TDAItemCondition ORDER BY Code', ('code', 'label')),
        'receipt-reasons': ('SELECT Code, Label FROM SC_Data.TDAReceiptReason ORDER BY Code', ('code', 'label')),
    }
    if resource not in queries:
        return json.dumps({'http_status': 404, 'error': 'Unknown reference'})
    sql, keys = queries[resource]
    rows = iris.sql.exec(sql)
    return json.dumps({'http_status': 200, 'resource': resource,
                       'items': [{key: value for key, value in zip(keys, row)} for row in rows]})


def next_lot(product_id, as_of, purpose=''):
    if not product_id or len(product_id) > 256:
        return json.dumps({'http_status': 400, 'error': 'productId is required'})
    purpose = purpose or 'unreserved'
    if purpose not in ('unreserved', 'preparation'):
        return json.dumps({'http_status': 400, 'error': 'purpose must be unreserved or preparation'})
    try:
        cutoff = date.fromisoformat(as_of)
    except (ValueError, OverflowError):
        return json.dumps({'http_status': 400, 'error': 'asOf must be an ISO date'})
    reservations = list(iris.sql.prepare('SELECT COUNT(*) FROM SC_Data.StockReservation WHERE productId=?').execute(product_id))
    if int(reservations[0][0]):
        return json.dumps({'http_status': 409, 'error': 'Application reservations are not yet reconciled with SCO inventory'})
    sql = ('SELECT uid, siteLocationId, quantity, quantityReserved, quantityUom, '
           'CAST(expirationDate AS VARCHAR(32)), lotNumber, status, locationNumber, CAST(storageDate AS VARCHAR(32)) FROM SC_Data.ProductInventory WHERE productId=?')
    candidates = []
    rows = list(iris.sql.prepare(sql).execute(product_id))
    blocked = {row[0] for row in iris.sql.exec('SELECT InventoryID FROM SC_Data.TDAInventoryBlock WHERE Active=1')}
    sample_cells = {row[0] for row in iris.sql.exec("SELECT ID FROM SC_Data.TDAStorageCell WHERE AreaID='SAMPLE'")}
    storage_cells = {row[0] for row in iris.sql.exec("SELECT ID FROM SC_Data.TDAStorageCell WHERE AreaID IN ('A','B')")}
    held = {}
    for inventory_id, quantity in iris.sql.exec("SELECT i.InventoryID,i.Quantity FROM SC_Data.TDAOrderPackageItem i JOIN SC_Data.TDAOrderPackage p ON p.ID=i.PackageID WHERE p.Status IN ('PREPARING','READY')"):
        held[inventory_id] = held.get(inventory_id, 0.0) + float(quantity)
    total_reserved = sum(float(row[3] or 0) for row in rows)
    eligible_total = 0
    for row in rows:
        uid, site, quantity, reserved, unit, expiry, lot, status, cell, storage = row
        if uid in blocked or cell in sample_cells or not expiry or status not in (None, ''):
            continue  # Status semantics are unverified: do not claim a non-empty status is usable.
        if cell not in storage_cells:
            continue
        expiry_dt = datetime.fromisoformat(str(expiry))
        physical = float(quantity or 0)
        available = max(0.0, physical - held.get(uid, 0.0))
        if expiry_dt.date() >= cutoff and physical > 0:
            eligible_total += physical
            if available > 0:
                candidates.append((expiry_dt, str(uid), site, available, unit, lot, storage))
    unreserved = eligible_total - total_reserved
    if not candidates or (purpose == 'unreserved' and unreserved <= 0):
        return json.dumps({'http_status': 404, 'error': 'No eligible lot found'})
    earliest_day = min(candidate[0].date() for candidate in candidates)
    tied = [candidate for candidate in candidates if candidate[0].date() == earliest_day]
    if len(tied) > 1 and any(not candidate[6] for candidate in tied):
        return json.dumps({'http_status': 409, 'error': 'Cannot establish FEFO tie order: storage date is missing'})
    expiry, uid, site, available, unit, lot, storage = min(tied, key=lambda candidate: (str(candidate[6] or ''), candidate[1]))
    if purpose == 'unreserved':
        available = min(available, unreserved)
    return json.dumps({'http_status': 200, 'inventoryId': uid, 'productId': product_id,
                       'siteLocationId': site, 'availableQuantity': available,
                       'unit': unit, 'lotNumber': lot, 'expirationDate': expiry.isoformat(), 'storageDate': str(storage) if storage else None,
                       'asOf': as_of, 'purpose': purpose})
