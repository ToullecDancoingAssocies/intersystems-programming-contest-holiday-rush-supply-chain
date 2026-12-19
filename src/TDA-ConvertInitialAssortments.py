"""Convert fictional initial assortment inventory into physical BOM components."""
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


def apply():
    iris.sql.exec('START TRANSACTION')
    try:
        environment = load('tda_environment', 'TDA-Environment.py')
        reservations = load('tda_reservations', 'TDA-Reservations.py')
        rules = load('tda_components', 'TDA-OrderComponents.py')
        environment.lock()
        rows = query("SELECT i.uid,i.productId,i.siteLocationId,i.quantity,i.quantityUom,i.locationNumber,i.lotNumber,CAST(i.expirationDate AS VARCHAR(32)),CAST(i.storageDate AS VARCHAR(32)),i.status FROM SC_Data.ProductInventory i WHERE i.quantity>0 AND EXISTS (SELECT 1 FROM SC_Data.BOM b WHERE b.productId=i.productId AND (b.isAlternate IS NULL OR b.isAlternate=0)) ORDER BY i.uid")
        plan = []
        for uid, product, site, quantity, unit, cell, lot, expiry, stored, status in rows:
            if site != 'LOC-WARE-001' or str(unit or '').upper() != 'EACH' or not cell or not lot or not expiry or not stored or status not in (None, ''):
                raise ValueError('Assortment inventory requires a valid site, EACH unit, cell, lot and dates and no status: ' + str(uid))
            if not query("SELECT ID FROM SC_Data.TDAStorageCell WHERE ID=? AND AreaID IN ('A','B')", cell):
                raise ValueError('Assortment inventory is not in area A or B: ' + str(uid))
            if query('SELECT ID FROM SC_Data.TDAInventoryBlock WHERE InventoryID=? AND Active=1', uid):
                raise ValueError('An actively blocked assortment requires manual block propagation: ' + str(uid))
            def bom(product_id):
                return query('SELECT itemId,quantity,unitOfMeasure,isAlternate FROM SC_Data.BOM WHERE productId=?', product_id)
            components = rules.required_items([{'productId': str(product), 'quantity': str(quantity)}], bom)
            for component in components:
                amount = Decimal(component['quantity'])
                if component['unit'] != 'EACH' or amount <= 0 or amount >= Decimal('1000000000000000') or amount.as_tuple().exponent < -3:
                    raise ValueError('Invalid component quantity or unit for ' + str(uid))
                child = 'TDA-COMP-' + uuid.uuid5(uuid.NAMESPACE_URL, 'tda-assortment-conversion:' + str(uid) + ':' + component['productId']).hex
                if query('SELECT uid FROM SC_Data.ProductInventory WHERE uid=?', child):
                    raise ValueError('Component ID already exists: ' + child)
                options = query('SELECT ps.uid,ps.unitPrice,ps.currency,w.UnitWeightKg FROM SC_Data.ProductSupplier ps JOIN SC_Data.TDAProductSupplierWeight w ON w.ProductSupplierID=ps.uid WHERE ps.productId=? AND UPPER(ps.unitOfMeasure)=? ORDER BY ps.uid', component['productId'], 'EACH')
                if not options:
                    raise ValueError('Missing supplier data for ' + component['productId'])
                selection = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-demo-inventory-source:' + child).int % len(options)
                assoc, price, currency, weight = options[selection]
                if not currency or price in (None, '') or Decimal(str(price)) < 0 or Decimal(str(weight)) <= 0:
                    raise ValueError('Invalid supplier data for ' + component['productId'])
                plan.append({'source': str(uid), 'inventoryId': child, 'productId': component['productId'], 'quantity': str(amount),
                             'site': str(site), 'cell': str(cell), 'expiration': str(expiry), 'storage': str(stored),
                             'lot': 'DEMO-' + uuid.uuid5(uuid.NAMESPACE_URL, 'tda-converted-lot:' + str(uid) + ':' + component['productId']).hex,
                             'association': str(assoc), 'price': str(price), 'currency': str(currency), 'weight': str(weight)})
        if not rows:
            iris.sql.exec('COMMIT')
            return {'parents': 0, 'components': 0, 'backup': None}
        backup_dir = Path('/external/dur/tda-assortment-conversion')
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup_path = backup_dir / ('before-' + uuid.uuid4().hex + '.json')
        with backup_path.open('x', encoding='utf-8') as backup:
            json.dump({'parents': [[None if v in (None, '') else str(v) for v in row] for row in rows], 'components': plan}, backup, ensure_ascii=False, indent=2)
        previous = reservations.physical_snapshot()
        for item in plan:
            query('INSERT INTO SC_Data.ProductInventory (uid,productId,siteLocationId,quantity,quantityUom,quantityReserved,quantityReservedUom,locationNumber,lotNumber,expirationDate,storageDate) VALUES (?,?,?,?,?,0,?,?,?,CAST(? AS TIMESTAMP),CAST(? AS TIMESTAMP))', item['inventoryId'], item['productId'], item['site'], item['quantity'], 'EACH', 'EACH', item['cell'], item['lot'], item['expiration'], item['storage'])
            query('INSERT INTO SC_Data.TDAInventoryProvenance (InventoryID,ProductSupplierID,UnitWeightKg,UnitPrice,Currency,Source,SourceInventoryID) VALUES (?,?,?,?,?,?,?)', item['inventoryId'], item['association'], item['weight'], item['price'], item['currency'], 'FICTIONAL', item['source'])
        for row in rows:
            query('UPDATE SC_Data.ProductInventory SET quantity=0 WHERE uid=?', row[0])
        for item in plan:
            found = query('SELECT quantity FROM SC_Data.ProductInventory WHERE uid=?', item['inventoryId'])
            if not found or Decimal(str(found[0][0])) != Decimal(item['quantity']):
                raise ValueError('Component quantity verification failed')
        reservations.reconcile(previous)
        iris.sql.exec('COMMIT')
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise
    return {'parents': len(rows), 'components': len(plan), 'backup': str(backup_path)}
