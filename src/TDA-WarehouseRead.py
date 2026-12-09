"""Read-only warehouse queries over the SCO inventory snapshot."""
from datetime import date, datetime, time, timedelta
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


def next_lot(product_id, as_of):
    if not product_id or len(product_id) > 256:
        return json.dumps({'http_status': 400, 'error': 'productId is required'})
    try:
        cutoff = datetime.combine(date.fromisoformat(as_of) + timedelta(days=21), time.max)
    except (ValueError, OverflowError):
        return json.dumps({'http_status': 400, 'error': 'asOf must be an ISO date'})
    reservations = list(iris.sql.prepare('SELECT COUNT(*) FROM SC_Data.StockReservation WHERE productId=?').execute(product_id))
    if int(reservations[0][0]):
        return json.dumps({'http_status': 409, 'error': 'Application reservations are not yet reconciled with SCO inventory'})
    sql = ('SELECT uid, siteLocationId, quantity, quantityReserved, quantityUom, '
           'expirationDate, lotNumber, status FROM SC_Data.ProductInventory WHERE productId=?')
    candidates = []
    for row in iris.sql.prepare(sql).execute(product_id):
        uid, site, quantity, reserved, unit, expiry, lot, status = row
        if expiry is None or status not in (None, ''):
            continue  # Status semantics are unverified: do not claim a non-empty status is usable.
        expiry_dt = datetime.fromisoformat(str(expiry))
        available = float(quantity or 0) - float(reserved or 0)
        if expiry_dt > cutoff and available > 0:
            candidates.append((expiry_dt, str(uid), site, available, unit, lot))
    if not candidates:
        return json.dumps({'http_status': 404, 'error': 'No eligible lot found'})
    expiry, uid, site, available, unit, lot = min(candidates)
    return json.dumps({'http_status': 200, 'inventoryId': uid, 'productId': product_id,
                       'siteLocationId': site, 'availableQuantity': available,
                       'unit': unit, 'lotNumber': lot, 'expirationDate': expiry.isoformat(),
                       'asOf': as_of})
