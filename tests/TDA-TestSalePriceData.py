"""Verify fictional selling prices against the saved supplier/BOM inputs."""
from decimal import Decimal, ROUND_HALF_UP
import importlib.util
import json
import os
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('fixture', Path(__file__).with_name('TDA-TestEnvironmentRest.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)
spec = importlib.util.spec_from_file_location('components', Path(__file__).resolve().parents[1] / 'src' / 'TDA-OrderComponents.py')
components = importlib.util.module_from_spec(spec)
spec.loader.exec_module(components)


class SalePriceDataTests(unittest.TestCase):
    def test_prices_match_approved_formula(self):
        path = os.environ.get('TDA_SALE_PRICE_BACKUP')
        if not path:
            self.skipTest('Set TDA_SALE_PRICE_BACKUP to the local saved inputs')
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        bom = {}
        for product, item, quantity, unit, alternate in data['bom']:
            bom.setdefault(product, []).append((item, quantity, unit, alternate not in (None, '', '0', 'False')))
        offers = {}
        for _, product, _, price, currency, unit in data['suppliers']:
            if price is not None and currency == 'USD' and unit == 'EACH':
                offers.setdefault(product, []).append(Decimal(price))
        products = sorted({product for product in offers if not product.startswith('TDA-')} | {product for product in bom if not product.startswith('TDA-')})
        self.assertTrue(products)
        for product in products:
            required = components.required_items([{'productId': product, 'quantity': 1}], lambda key: bom.get(key, []))
            cost = sum((sum(offers[item['productId']], Decimal(0))/len(offers[item['productId']])*Decimal(item['quantity']) for item in required), Decimal(0))
            expected = (cost * Decimal('1.5')).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAProductSalePrice WHERE ProductID='" + product + "' AND UnitPrice=" + str(expected) + " AND Currency='USD' AND Source='FICTIONAL'"), 1, product)


if __name__ == '__main__':
    unittest.main()
