"""Fill missing fictional supplier prices, unit weights and initial-stock provenance."""
from decimal import Decimal
import json
from pathlib import Path
import uuid
import iris


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


def generated(association_id, product_id):
    number = int.from_bytes(uuid.uuid5(uuid.NAMESPACE_URL, 'tda-demo-commercial:' + str(association_id)).bytes, 'big')
    # Broad illustrative categories; these values are not real product specifications.
    if str(product_id) in ('PART-FIR', 'PART-SPRUCE'):
        grams = 5000 + number % 10001
    elif str(product_id) in ('PART-SADDLE', 'PART-DRONE', 'PART-XBOX'):
        grams = 3000 + number % 5001
    else:
        grams = 250 + number % 2751
    cents = 200 + (number // 10000) % 9801
    return Decimal(grams) / 1000, Decimal(cents) / 100


def apply():
    iris.sql.exec('START TRANSACTION')
    try:
        query("UPDATE SC_Data.TDAReservationControl SET Revision=Revision+1 WHERE ID='CONFIG'")
        query("UPDATE SC_Data.TDAReservationControl SET Revision=Revision+1 WHERE ID='GLOBAL'")
        associations = query('SELECT uid,productId,supplierId,unitPrice,currency,unitOfMeasure FROM SC_Data.ProductSupplier ORDER BY uid')
        if not associations:
            raise ValueError('No product-supplier associations found')
        if query("SELECT COUNT(*) FROM SC_Data.ProductSupplier ps LEFT JOIN SC_Data.Product p ON p.uid=ps.productId LEFT JOIN SC_Data.Supplier s ON s.uid=ps.supplierId WHERE ps.uid IS NULL OR p.uid IS NULL OR s.uid IS NULL")[0][0]:
            raise ValueError('Invalid product-supplier reference')
        if query("SELECT COUNT(*) FROM (SELECT productId,supplierId,COUNT(*) n FROM SC_Data.ProductSupplier GROUP BY productId,supplierId HAVING COUNT(*)>1) d")[0][0]:
            raise ValueError('Duplicate product-supplier association')
        stock = query("SELECT i.uid,i.productId,i.quantity FROM SC_Data.ProductInventory i WHERE i.quantity>0 AND NOT EXISTS (SELECT 1 FROM SC_Data.BOM b WHERE b.productId=i.productId AND (b.isAlternate IS NULL OR b.isAlternate=0)) ORDER BY i.uid")
        if query("SELECT COUNT(*) FROM SC_Data.ProductInventory i WHERE i.quantity>0 AND NOT EXISTS (SELECT 1 FROM SC_Data.BOM b WHERE b.productId=i.productId AND (b.isAlternate IS NULL OR b.isAlternate=0)) AND NOT EXISTS (SELECT 1 FROM SC_Data.ProductSupplier ps WHERE ps.productId=i.productId)")[0][0]:
            raise ValueError('A physical inventory row has no supplier association')
        backup_dir = Path('/external/dur/tda-commercial-setup')
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup_path = backup_dir / ('before-' + uuid.uuid4().hex + '.json')
        with backup_path.open('x', encoding='utf-8') as backup:
            json.dump({'productSuppliers': [[None if v in (None, '') else str(v) for v in row] for row in associations],
                       'physicalInventory': [[str(v) for v in row] for row in stock]}, backup, ensure_ascii=False, indent=2)
        changes = {'prices': 0, 'currencies': 0, 'units': 0, 'weights': 0, 'provenance': 0}
        for uid, product, supplier, price, currency, unit in associations:
            weight, fictional_price = generated(uid, product)
            if price in (None, ''):
                if currency not in (None, '', 'USD'):
                    raise ValueError('Cannot invent a price in an existing non-USD currency')
                query('UPDATE SC_Data.ProductSupplier SET unitPrice=? WHERE uid=?', str(fictional_price), uid)
                price = fictional_price
                changes['prices'] += 1
            elif not currency:
                raise ValueError('Existing price without a currency requires review')
            if currency in (None, ''):
                query("UPDATE SC_Data.ProductSupplier SET currency='USD' WHERE uid=?", uid)
                changes['currencies'] += 1
            elif str(currency).upper() != 'USD':
                raise ValueError('Non-USD supplier prices require currency conversion')
            if unit in (None, ''):
                query("UPDATE SC_Data.ProductSupplier SET unitOfMeasure='EACH' WHERE uid=?", uid)
                changes['units'] += 1
            elif str(unit).upper() != 'EACH':
                raise ValueError('Non-EACH supplier association requires conversion')
            if not query('SELECT ProductSupplierID FROM SC_Data.TDAProductSupplierWeight WHERE ProductSupplierID=?', uid):
                query('INSERT INTO SC_Data.TDAProductSupplierWeight (ProductSupplierID,UnitWeightKg,Source) VALUES (?,?,?)', uid, str(weight), 'FICTIONAL')
                changes['weights'] += 1
        for inventory_id, product, quantity in stock:
            if query('SELECT InventoryID FROM SC_Data.TDAInventoryProvenance WHERE InventoryID=?', inventory_id):
                continue
            options = query('SELECT ps.uid,ps.unitPrice,ps.currency,w.UnitWeightKg FROM SC_Data.ProductSupplier ps JOIN SC_Data.TDAProductSupplierWeight w ON w.ProductSupplierID=ps.uid WHERE ps.productId=? ORDER BY ps.uid', product)
            if not options:
                raise ValueError('No usable fictional supplier for ' + str(product))
            selection = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-demo-inventory-source:' + str(inventory_id)).int % len(options)
            association_id, price, currency, weight = options[selection]
            if Decimal(str(price)) < 0 or Decimal(str(weight)) <= 0 or str(currency) != 'USD':
                raise ValueError('Invalid supplier data for ' + str(product))
            query('INSERT INTO SC_Data.TDAInventoryProvenance (InventoryID,ProductSupplierID,UnitWeightKg,UnitPrice,Currency,Source,SourceInventoryID) VALUES (?,?,?,?,?,?,NULL)', inventory_id, association_id, str(weight), str(price), currency, 'FICTIONAL')
            changes['provenance'] += 1
        iris.sql.exec('COMMIT')
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise
    return {'changes': changes, 'backup': str(backup_path), 'physicalRows': len(stock)}
