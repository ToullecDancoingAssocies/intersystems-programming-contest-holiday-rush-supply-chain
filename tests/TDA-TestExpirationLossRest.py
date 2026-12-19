"""Verify Sam's expiration loss in real IRIS, including safe retries."""
import importlib.util
import os
from pathlib import Path
import unittest
import uuid

spec = importlib.util.spec_from_file_location('fixture', Path(__file__).with_name('TDA-TestEnvironmentRest.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class ExpirationLossTests(unittest.TestCase):
    def test_partial_loss_and_idempotent_retry(self):
        suffix = uuid.uuid4().hex
        product = 'TDA-LOSS-' + suffix
        inventory = 'TDA-LOSS-INV-' + suffix
        fixture.sql_batch([
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + product + "','Expiration loss test','EACH')",
            "INSERT INTO SC_Data.ProductInventory (uid,productId,siteLocationId,locationNumber,quantity,quantityUom,lotNumber,expirationDate) VALUES ('" + inventory + "','" + product + "','LOC-WARE-001','A-003',5,'EACH','TEST',CAST('2020-01-01 00:00:00' AS TIMESTAMP))",
        ])
        token = None
        try:
            status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
            self.assertEqual(status, 200, login)
            token = login['access_token']
            path = '/inventory/' + inventory + '/expiration-loss'
            payload = {'requestId': 'loss-' + suffix, 'quantity': 2, 'asOf': '2026-12-19'}
            self.assertEqual(fixture.api.rest_request('POST', path, payload, token)[0], 409)
            status, check = fixture.api.rest_request('POST', '/inventory/expiration-check', {'inventoryId': inventory, 'asOf': '2026-12-19'}, token)
            self.assertEqual(status, 200, check)
            status, result = fixture.api.rest_request('POST', path, payload, token)
            self.assertEqual(status, 201, result)
            loss_id = result['lossId']
            self.assertFalse(result['valuationRecorded'])
            status, again = fixture.api.rest_request('POST', path, payload, token)
            self.assertEqual(status, 200, again)
            self.assertTrue(again['duplicate'])
            self.assertEqual(fixture.api.rest_request('POST', path, dict(payload, quantity=3), token)[0], 409)
            self.assertEqual(fixture.api.rest_request('POST', path, dict(payload, requestId='excess-' + suffix, quantity=4), token)[0], 409)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.ProductInventory WHERE uid='" + inventory + "' AND quantity=3"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.InventoryLoss WHERE uid='" + loss_id + "' AND inventoryRecordId='" + inventory + "' AND quantity=2 AND reason='EXPIRATION'"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAInventoryBlock WHERE InventoryID='" + inventory + "' AND BlockType='EXPIRATION' AND Active=1"), 1)
        finally:
            fixture.sql_batch(["UPDATE SC_Data.ProductInventory SET locationNumber=NULL,quantity=0,quantityReserved=0 WHERE uid='" + inventory + "'"])
            if token:
                fixture.api.rest_request('GET', '/alerts?productId=' + product, token=token)


if __name__ == '__main__':
    unittest.main()
