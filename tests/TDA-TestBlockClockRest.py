"""Reject backwards expiration block changes without altering the lot."""
from datetime import date, timedelta
import importlib.util
import os
from pathlib import Path
import unittest
import uuid

spec = importlib.util.spec_from_file_location('fixture', Path(__file__).with_name('TDA-TestEnvironmentRest.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class BlockClockTests(unittest.TestCase):
    def test_expiration_update_cannot_undo_a_later_block(self):
        suffix = uuid.uuid4().hex
        product, inventory, block = 'TDA-BLOCKCLOCK-' + suffix, 'TDA-BLOCKINV-' + suffix, uuid.uuid4().hex
        fixture.sql_batch([
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + product + "','Block clock fixture','EACH')",
            "INSERT INTO SC_Data.ProductInventory (uid,productId,siteLocationId,locationNumber,quantity,quantityUom,expirationDate) VALUES ('" + inventory + "','" + product + "','LOC-WARE-001','A-001',1,'EACH',CAST('2020-01-01 00:00:00' AS TIMESTAMP))",
            "INSERT INTO SC_Data.TDAInventoryBlock (ID,InventoryID,BlockType,Active,Reason,ChangedAt) VALUES ('" + block + "','" + inventory + "','EXPIRATION',1,'EXPIRED',CAST('2026-12-20 12:00:00' AS TIMESTAMP))",
        ])
        try:
            status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
            self.assertEqual(status, 200, login)
            token = login['access_token']
            status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId':'TDA-BLOCKCLOCK-' + suffix, 'durationSeconds':600, 'hourSeconds':60}, token)
            self.assertEqual(status, 201, run)
            future = (date.fromisoformat(run['simulatedStart'][:10]) + timedelta(days=1)).isoformat()
            status, result = fixture.api.rest_request('POST', '/inventory/expiration-check', {'runId':run['runId'], 'inventoryId':inventory, 'asOf':future}, token)
            self.assertEqual(status, 409, result)
            status, result = fixture.api.rest_request('PUT', '/inventory/' + inventory + '/expiration', {'runId':run['runId'], 'asOf':future, 'expirationDate':'2035-01-01'}, token)
            self.assertEqual(status, 409, result)
            path = '/inventory/' + inventory + '/expiration'
            status, result = fixture.api.rest_request('PUT', path, {'asOf':'2026-12-19','expirationDate':'2035-01-01'}, token)
            self.assertEqual(status, 400, result)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.ProductInventory WHERE uid='" + inventory + "' AND expirationDate=CAST('2020-01-01 00:00:00' AS TIMESTAMP)"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAInventoryBlock WHERE ID='" + block + "' AND Active=1"), 1)
            status, result = fixture.api.rest_request('PUT', path, {'asOf':'2026-12-20','expirationDate':'2035-01-01'}, token)
            self.assertEqual(status, 200, result)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAInventoryBlock WHERE ID='" + block + "' AND Active=0"), 1)
        finally:
            fixture.sql_batch(["UPDATE SC_Data.ProductInventory SET quantity=0,quantityReserved=0 WHERE uid='" + inventory + "'", "UPDATE SC_Data.TDAInventoryBlock SET Active=0 WHERE ID='" + block + "'"])


if __name__ == '__main__':
    unittest.main()
