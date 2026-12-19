"""Verify fictional commercial references and an initial conversion backup in IRIS."""
from decimal import Decimal
import importlib.util
import json
import os
from pathlib import Path
import re
import unittest

spec = importlib.util.spec_from_file_location('fixture', Path(__file__).with_name('TDA-TestEnvironmentRest.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class DemoInitialDataTests(unittest.TestCase):
    def test_commercial_references_and_conversion(self):
        sql = fixture.sql_count
        self.assertEqual(sql("SELECT COUNT(*) FROM SC_Data.ProductInventory i WHERE i.quantity>0 AND EXISTS (SELECT 1 FROM SC_Data.BOM b WHERE b.productId=i.productId AND (b.isAlternate IS NULL OR b.isAlternate=0))"), 0)
        self.assertEqual(sql("SELECT COUNT(*) FROM SC_Data.ProductInventory i LEFT JOIN SC_Data.TDAInventoryProvenance p ON p.InventoryID=i.uid LEFT JOIN SC_Data.ProductSupplier ps ON ps.uid=p.ProductSupplierID WHERE i.quantity>0 AND (p.InventoryID IS NULL OR ps.uid IS NULL OR ps.productId<>i.productId OR p.UnitWeightKg<=0 OR p.UnitPrice<0)"), 0)
        self.assertEqual(sql("SELECT COUNT(*) FROM SC_Data.ProductSupplier ps LEFT JOIN SC_Data.TDAProductSupplierWeight w ON w.ProductSupplierID=ps.uid WHERE ps.unitPrice IS NULL OR ps.currency IS NULL OR ps.unitOfMeasure IS NULL OR w.ProductSupplierID IS NULL OR w.UnitWeightKg<=0"), 0)
        backup = os.environ.get('TDA_CONVERSION_BACKUP')
        if not backup:
            self.skipTest('Set TDA_CONVERSION_BACKUP to validate the before-conversion snapshot')
        data = json.loads(Path(backup).read_text(encoding='utf-8'))
        for item in data['components']:
            for field in ('inventoryId', 'source', 'productId'):
                self.assertRegex(item[field], r'^[A-Za-z0-9_-]+$')
            quantity = str(Decimal(item['quantity']))
            self.assertEqual(sql("SELECT COUNT(*) FROM SC_Data.ProductInventory i JOIN SC_Data.TDAInventoryProvenance p ON p.InventoryID=i.uid WHERE i.uid='" + item['inventoryId'] + "' AND i.productId='" + item['productId'] + "' AND i.quantity=" + quantity + " AND p.SourceInventoryID='" + item['source'] + "'"), 1)
        for row in data['parents']:
            self.assertRegex(row[0], r'^[A-Za-z0-9_-]+$')
            self.assertEqual(sql("SELECT COUNT(*) FROM SC_Data.ProductInventory WHERE uid='" + row[0] + "' AND quantity=0"), 1)


if __name__ == '__main__':
    unittest.main()
