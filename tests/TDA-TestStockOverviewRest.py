"""Verify A/B eligibility and negative availability against real IRIS."""
import importlib.util
import os
from pathlib import Path
import unittest
import uuid

spec = importlib.util.spec_from_file_location('fixture', Path(__file__).with_name('TDA-TestEnvironmentRest.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class StockOverviewTests(unittest.TestCase):
    def test_reserved_balance_excludes_quarantined_stock(self):
        suffix = uuid.uuid4().hex
        product = 'TDA-STOCKVIEW-' + suffix
        a, b, reserved = ('TDA-VIEW-' + name + '-' + suffix for name in ('A', 'B', 'R'))
        block = uuid.uuid4().hex
        fixture.sql_batch([
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + product + "','Stock view fixture','EACH')",
            *["INSERT INTO SC_Data.ProductInventory (uid,productId,siteLocationId,locationNumber,quantity,quantityUom,quantityReserved,quantityReservedUom) VALUES ('" + uid + "','" + product + "','LOC-WARE-001'," + ("NULL" if cell is None else "'" + cell + "'") + "," + str(qty) + ",'EACH'," + str(held) + ",'EACH')" for uid, cell, qty, held in ((a, 'A-001', 2, 0), (b, 'B-001', 3, 0), (reserved, None, 0, 6))],
            "INSERT INTO SC_Data.TDAInventoryBlock (ID,InventoryID,BlockType,Active,Reason,ChangedAt) VALUES ('" + block + "','" + b + "','ENVIRONMENT',1,'TEST',CURRENT_TIMESTAMP)",
        ])
        try:
            status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
            self.assertEqual(status, 200, login)
            status, result = fixture.api.rest_request('GET', '/stock-overview', token=login['access_token'])
            self.assertEqual(status, 200, result)
            item = next(row for row in result['items'] if row['productId'] == product)
            self.assertEqual((float(item['storageA']), float(item['storageB']), float(item['reserved']), float(item['available'])), (2, 0, 6, -4))
        finally:
            fixture.sql_batch(["UPDATE SC_Data.ProductInventory SET quantity=0,quantityReserved=0 WHERE uid IN ('" + a + "','" + b + "','" + reserved + "')", "UPDATE SC_Data.TDAInventoryBlock SET Active=0 WHERE ID='" + block + "'"])


if __name__ == '__main__':
    unittest.main()
