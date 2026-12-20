"""Verify game-scoped expiration loss, storage closure and valuation in IRIS."""
from datetime import datetime, timedelta
import importlib.util
import os
from pathlib import Path
import unittest
import uuid

spec = importlib.util.spec_from_file_location('fixture', Path(__file__).with_name('TDA-TestEnvironmentRest.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class ScopedExpirationLossTests(unittest.TestCase):
    def test_loss_is_timed_and_valued_once(self):
        suffix = uuid.uuid4().hex
        product, association, inventory = ('TDA-' + item + '-' + suffix for item in ('EXPCOST','EXPCOSTPS','EXPCOSTINV'))
        block = uuid.uuid4().hex
        fixture.sql_batch([
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + product + "','Scoped expiration loss test','EACH')",
            "INSERT INTO SC_Data.ProductSupplier (uid,productId,supplierId,unitPrice,currency,unitOfMeasure) VALUES ('" + association + "','" + product + "','ARSENAL',10,'USD','EACH')",
            "INSERT INTO SC_Data.TDAProductSupplierWeight (ProductSupplierID,UnitWeightKg,Source) VALUES ('" + association + "',2,'TEST')",
            "INSERT INTO SC_Data.ProductInventory (uid,productId,siteLocationId,locationNumber,quantity,quantityUom,lotNumber,expirationDate,storageDate) VALUES ('" + inventory + "','" + product + "','LOC-WARE-001','A-003',5,'EACH','TEST',CAST('2020-01-01 00:00:00' AS TIMESTAMP),CAST('2019-01-01 00:00:00' AS TIMESTAMP))",
            "INSERT INTO SC_Data.TDAInventoryProvenance (InventoryID,ProductSupplierID,UnitWeightKg,UnitPrice,Currency,Source) VALUES ('" + inventory + "','" + association + "',2,10,'USD','TEST')",
            "INSERT INTO SC_Data.TDAInventoryBlock (ID,InventoryID,BlockType,Active,Reason,ReadingID,ChangedAt) VALUES ('" + block + "','" + inventory + "','EXPIRATION',1,'EXPIRED',NULL,CURRENT_TIMESTAMP)",
        ])
        try:
            status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
            self.assertEqual(status, 200, login)
            token = login['access_token']
            status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-EXPCOST-' + suffix, 'durationSeconds': 600, 'hourSeconds': 60}, token)
            self.assertEqual(status, 201, run)
            run_id = run['runId']
            day = run['simulatedStart'][:10]
            path = '/inventory/' + inventory + '/expiration-loss'
            body = {'requestId': 'loss-' + suffix, 'runId': run_id, 'asOf': day, 'quantity': 2}
            status, result = fixture.api.rest_request('POST', path, body, token)
            self.assertEqual(status, 201, result)
            self.assertTrue(result['valuationRecorded'])
            self.assertEqual(fixture.api.rest_request('POST', path, body, token)[0], 200)
            self.assertEqual(fixture.api.rest_request('POST', path, dict(body, quantity=3), token)[0], 409)
            wrong = dict(body, requestId='wrong-' + suffix, asOf=(datetime.fromisoformat(day)+timedelta(days=1)).date().isoformat())
            self.assertEqual(fixture.api.rest_request('POST', path, wrong, token)[0], 409)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.ProductInventory WHERE uid='" + inventory + "' AND quantity=3"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAStorageSegment WHERE RunID='" + run_id + "' AND InventoryID='" + inventory + "' AND Quantity=2 AND EndReason='EXPIRATION_LOSS' AND TargetID='" + result['lossId'] + "'"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDASimulationEvent WHERE RunID='" + run_id + "' AND EventType='EXPIRATION_LOSS' AND Status='COMPLETED'"), 1)
            status, finance = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/financials', token=token)
            self.assertEqual(status, 200, finance)
            self.assertEqual(finance['totals']['lossCost'], '20.00')
        finally:
            fixture.sql_batch(["UPDATE SC_Data.ProductInventory SET quantity=0,quantityReserved=0 WHERE uid='" + inventory + "'", "UPDATE SC_Data.TDAInventoryBlock SET Active=0 WHERE ID='" + block + "'"])


if __name__ == '__main__':
    unittest.main()
