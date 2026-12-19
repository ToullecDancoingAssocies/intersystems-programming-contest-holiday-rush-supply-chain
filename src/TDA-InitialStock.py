"""Complete missing fields in fictional initial SCO stock without changing quantities."""
from datetime import date, timedelta
from decimal import Decimal
import importlib.util
import json
from pathlib import Path
import uuid
import iris


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, '/opt/tda-python/' + filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def apply(as_of_text):
    as_of = date.fromisoformat(as_of_text)
    iris.sql.exec('START TRANSACTION')
    try:
        env = load('tda_environment', 'TDA-Environment.py')
        reservations = load('tda_reservations', 'TDA-Reservations.py')
        env.lock()
        rows = query('SELECT uid,productId,siteLocationId,quantity,quantityReserved,locationNumber,lotNumber,CAST(expirationDate AS VARCHAR(32)),CAST(storageDate AS VARCHAR(32)) FROM SC_Data.ProductInventory WHERE quantity>0 ORDER BY uid')
        sites = {str(row[2]) for row in rows}
        if sites != {'LOC-WARE-001'}:
            raise ValueError('Expected positive inventory at the single demonstrator warehouse')
        if query("SELECT COUNT(*) FROM SC_Data.ProductInventory i LEFT JOIN SC_Data.Product p ON p.uid=i.productId LEFT JOIN SC_Data.Location l ON l.uid=i.siteLocationId WHERE i.quantity>0 AND (p.uid IS NULL OR l.uid IS NULL)")[0][0]:
            raise ValueError('Positive inventory has missing product or site references')
        cells = query("SELECT ID,AreaID FROM SC_Data.TDAStorageCell WHERE AreaID IN ('A','B') ORDER BY AreaID,CellNumber")
        by_area = {area: [str(uid) for uid, code in cells if code == area] for area in ('A', 'B')}
        if any(len(by_area[area]) != 100 for area in ('A', 'B')):
            raise ValueError('Expected exactly 100 cells in each storage area')
        snapshot = [{'inventoryId': str(uid), 'productId': str(product), 'siteLocationId': str(site),
                     'quantity': str(quantity), 'quantityReserved': None if reserved is None else str(reserved),
                     'cell': cell, 'lot': lot, 'expiration': expiry, 'storage': stored}
                    for uid, product, site, quantity, reserved, cell, lot, expiry, stored in rows]
        backup_dir = Path('/external/dur/tda-stock-setup')
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup_path = backup_dir / ('before-' + uuid.uuid4().hex + '.json')
        with backup_path.open('x', encoding='utf-8') as backup:
            json.dump({'asOf': as_of_text, 'inventory': snapshot}, backup, ensure_ascii=False, indent=2)
        previous_physical = reservations.physical_snapshot()
        counts = {'cells': 0, 'lots': 0, 'expirationDates': 0, 'storageDates': 0}
        for uid, product, site, quantity, reserved, cell, lot, expiry, stored in rows:
            token = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-demo-stock:' + str(uid))
            number = int.from_bytes(token.bytes, 'big')
            if not cell:
                area = 'A' if number % 2 == 0 else 'B'
                value = by_area[area][(number // 2) % 100]
                query('UPDATE SC_Data.ProductInventory SET locationNumber=? WHERE uid=?', value, uid)
                counts['cells'] += 1
            if not lot:
                query('UPDATE SC_Data.ProductInventory SET lotNumber=? WHERE uid=?', 'DEMO-' + token.hex, uid)
                counts['lots'] += 1
            if not expiry:
                expiry_date = as_of + timedelta(days=30 + number % 91)
                query('UPDATE SC_Data.ProductInventory SET expirationDate=CAST(? AS TIMESTAMP) WHERE uid=?', expiry_date.isoformat() + ' 00:00:00', uid)
                env.set_block(uid, product, 'EXPIRATION', False, 'VALID', as_of.isoformat() + ' 00:00:00')
                counts['expirationDates'] += 1
            else:
                expiry_date = date.fromisoformat(str(expiry)[:10])
            if not stored:
                # Never place the fictional storage date after an existing expiry.
                storage_date = min(as_of, expiry_date) - timedelta(days=1 + number % 30)
                query('UPDATE SC_Data.ProductInventory SET storageDate=CAST(? AS TIMESTAMP) WHERE uid=?', storage_date.isoformat() + ' 00:00:00', uid)
                counts['storageDates'] += 1
        current = query('SELECT uid,quantity FROM SC_Data.ProductInventory WHERE quantity>0 ORDER BY uid')
        if [(str(r[0]), Decimal(str(r[3]))) for r in rows] != [(str(r[0]), Decimal(str(r[1]))) for r in current]:
            raise ValueError('Physical quantities changed during setup')
        reservations.reconcile(previous_physical)
        iris.sql.exec('COMMIT')
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise
    return {'asOf': as_of_text, 'rows': len(rows), 'changes': counts, 'backup': str(backup_path)}
