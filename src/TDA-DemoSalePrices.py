"""Generate authorized fixed fictional selling prices from supplier and BOM costs."""
from decimal import Decimal, ROUND_HALF_UP
import importlib.util
import json
from pathlib import Path
import uuid
import iris


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


def apply():
    iris.sql.exec('START TRANSACTION')
    try:
        query("UPDATE SC_Data.TDAReservationControl SET Revision=Revision+1 WHERE ID='CONFIG'")
        products = query("SELECT p.uid FROM SC_Data.Product p WHERE p.uid NOT LIKE 'TDA-%' AND (EXISTS (SELECT 1 FROM SC_Data.ProductSupplier ps WHERE ps.productId=p.uid) OR EXISTS (SELECT 1 FROM SC_Data.BOM b WHERE b.productId=p.uid AND (b.isAlternate IS NULL OR b.isAlternate=0))) ORDER BY p.uid")
        prior = query('SELECT ProductID,UnitPrice,Currency,Source FROM SC_Data.TDAProductSalePrice ORDER BY ProductID')
        supplier_rows = query('SELECT uid,productId,supplierId,unitPrice,currency,unitOfMeasure FROM SC_Data.ProductSupplier ORDER BY uid')
        bom_rows = query('SELECT productId,itemId,quantity,unitOfMeasure,isAlternate FROM SC_Data.BOM ORDER BY productId,itemId')
        backup_dir = Path('/external/dur/tda-sale-price-setup')
        backup_dir.mkdir(parents=True, exist_ok=True)
        path = backup_dir / ('before-' + uuid.uuid4().hex + '.json')
        with path.open('x', encoding='utf-8') as backup:
            json.dump({'prices': [[None if v in (None, '') else str(v) for v in row] for row in prior], 'suppliers': [[None if v in (None, '') else str(v) for v in row] for row in supplier_rows], 'bom': [[None if v in (None, '') else str(v) for v in row] for row in bom_rows]}, backup, ensure_ascii=False, indent=2)
        spec = importlib.util.spec_from_file_location('tda_components', '/opt/tda-python/TDA-OrderComponents.py')
        components = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(components)
        def bom(product):
            return query('SELECT itemId,quantity,unitOfMeasure,isAlternate FROM SC_Data.BOM WHERE productId=?', product)
        added = 0
        for (product,) in products:
            if query('SELECT ProductID FROM SC_Data.TDAProductSalePrice WHERE ProductID=?', product):
                continue
            required = components.required_items([{'productId': str(product), 'quantity': 1}], bom)
            cost = Decimal(0)
            for item in required:
                offers = query('SELECT unitPrice,currency,unitOfMeasure FROM SC_Data.ProductSupplier WHERE productId=?', item['productId'])
                if not offers or item['unit'] != 'EACH':
                    raise ValueError('Missing physical component supplier price for ' + str(product))
                prices = []
                for price, currency, unit in offers:
                    if price in (None, '') or str(currency).upper() != 'USD' or str(unit).upper() != 'EACH':
                        raise ValueError('Unsupported or missing supplier price for ' + item['productId'])
                    value = Decimal(str(price))
                    if not value.is_finite() or value < 0:
                        raise ValueError('Invalid supplier price')
                    prices.append(value)
                cost += sum(prices, Decimal(0)) / len(prices) * Decimal(str(item['quantity']))
            sale = (cost * Decimal('1.5')).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
            if sale < 0 or sale >= Decimal('10000000000000000'):
                raise ValueError('Selling price out of range')
            query('INSERT INTO SC_Data.TDAProductSalePrice (ProductID,UnitPrice,Currency,Source) VALUES (?,?,?,?)', product, str(sale), 'USD', 'FICTIONAL')
            added += 1
        iris.sql.exec('COMMIT')
        return {'products': len(products), 'added': added, 'backup': str(path)}
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise
