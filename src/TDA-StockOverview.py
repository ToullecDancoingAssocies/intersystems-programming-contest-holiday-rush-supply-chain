"""Read physical A/B stock and aggregate sold-undelivered reservations."""
from decimal import Decimal
import json
import iris


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


def read():
    iris.sql.exec('START TRANSACTION')
    try:
        # Serialize with project workflows without changing their revision.
        if query("SELECT ID FROM SC_Data.TDAReservationControl WHERE ID='GLOBAL'"):
            query("UPDATE SC_Data.TDAReservationControl SET Revision=Revision WHERE ID='GLOBAL'")
        rows = query('SELECT uid,productId,quantity,quantityReserved,locationNumber,status,quantityUom,quantityReservedUom FROM SC_Data.ProductInventory')
        blocked = {str(row[0]) for row in query('SELECT InventoryID FROM SC_Data.TDAInventoryBlock WHERE Active=1')}
        cells = {str(uid): str(area) for uid, area in query("SELECT ID,AreaID FROM SC_Data.TDAStorageCell WHERE AreaID IN ('A','B')")}
        products = {}
        for uid, product, quantity, reserved, cell, status, unit, reserved_unit in rows:
            if not product:
                continue
            item = products.setdefault(str(product), {'A': Decimal(0), 'B': Decimal(0), 'reserved': Decimal(0), 'invalidUnit': False, 'hasQuantity': False})
            if Decimal(str(quantity or 0)) or Decimal(str(reserved or 0)):
                item['hasQuantity'] = True
            if (Decimal(str(quantity or 0)) and str(unit or '').upper() != 'EACH') or (Decimal(str(reserved or 0)) and str(reserved_unit or '').upper() != 'EACH'):
                item['invalidUnit'] = True
            item['reserved'] += Decimal(str(reserved or 0))
            area = cells.get(str(cell))
            if area and str(uid) not in blocked and status in (None, ''):
                item[area] += Decimal(str(quantity or 0))
        result = []
        for product, item in sorted(products.items()):
            if not item['hasQuantity']:
                continue
            physical = item['A'] + item['B']
            invalid = item['invalidUnit']
            result.append({'productId': product, 'storageA': None if invalid else str(item['A']), 'storageB': None if invalid else str(item['B']),
                           'eligibleStock': None if invalid else str(physical), 'reserved': None if invalid else str(item['reserved']),
                           'available': None if invalid else str(physical-item['reserved']), 'unit': 'EACH',
                           'issue': 'Unsupported or missing inventory unit' if invalid else None})
        iris.sql.exec('COMMIT')
        return json.dumps({'http_status': 200, 'items': result, 'scope': 'eligible A/B physical stock; reservations are global'})
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise
