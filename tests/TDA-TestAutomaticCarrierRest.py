"""Verify automatic carrier commitments and oversized dispatch in IRIS."""
import importlib.util
import json
import os
from pathlib import Path
import unittest
import uuid

spec = importlib.util.spec_from_file_location('fixture', Path(__file__).with_name('TDA-TestEnvironmentRest.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class AutomaticCarrierTests(unittest.TestCase):
    def test_quarantined_package_does_not_trigger_pickup(self):
        suffix = uuid.uuid4().hex
        product, inventory, package, item, block = ('TDA-' + kind + '-' + suffix for kind in ('AUTOP','AUTOI','AUTOPKG','AUTOITEM','AUTOBLOCK'))
        fixture.sql_batch([
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + product + "','Blocked automatic carrier fixture','EACH')",
            "INSERT INTO SC_Data.ProductInventory (uid,productId,siteLocationId,locationNumber,quantity,quantityUom,expirationDate) VALUES ('" + inventory + "','" + product + "','LOC-WARE-001','A-001',1,'EACH',CAST('2035-01-01 00:00:00' AS TIMESTAMP))",
            "INSERT INTO SC_Data.TDAInventoryBlock (ID,InventoryID,BlockType,Active,Reason,ChangedAt) VALUES ('" + block + "','" + inventory + "','ENVIRONMENT',1,'TEST',CURRENT_TIMESTAMP)",
        ])
        run_id = None
        try:
            status, login = fixture.api.rest_request('POST','/login',{'user':os.environ.get('TDA_TEST_USER','TDA'),'password':os.environ.get('TDA_TEST_PASSWORD','TDA')})
            self.assertEqual(status,200,login)
            token = login['access_token']
            status, run = fixture.api.rest_request('POST','/game-runs',{'gameId':'TDA-AUTOBLOCK-'+suffix,'durationSeconds':600,'hourSeconds':60},token)
            self.assertEqual(status,201,run)
            run_id=run['runId']
            fixture.sql_batch([
                "INSERT INTO SC_Data.TDAOrderPackage (ID,RunID,OrderID,Status,WeightKg,CreatedAt) VALUES ('" + package + "','" + run_id + "','ORDER-" + suffix + "','READY',101,CAST('" + run['simulatedStart'] + "' AS TIMESTAMP))",
                "INSERT INTO SC_Data.TDAOrderPackageItem (ID,PackageID,SalesOrderLineID,InventoryID,ProductID,Quantity,UnitWeightKg,UnitPrice,Currency) VALUES ('" + item + "','" + package + "','LINE-" + suffix + "','" + inventory + "','" + product + "',1,101,10,'USD')",
            ])
            path='/game-runs/'+run_id+'/carrier-requests/automatic'
            status, result=fixture.api.rest_request('POST',path,{},token)
            self.assertEqual(status,200,result)
            self.assertEqual(result['processed'],0)
            fixture.sql_batch(["UPDATE SC_Data.TDAInventoryBlock SET Active=0 WHERE ID='" + block + "'", "UPDATE SC_Data.ProductInventory SET expirationDate=CAST('2020-01-01 00:00:00' AS TIMESTAMP) WHERE uid='" + inventory + "'"])
            status, result=fixture.api.rest_request('POST',path,{},token)
            self.assertEqual(status,200,result)
            self.assertEqual(result['processed'],0)
            fixture.sql_batch(["UPDATE SC_Data.ProductInventory SET expirationDate=CAST('2035-01-01 00:00:00' AS TIMESTAMP) WHERE uid='" + inventory + "'"])
            status, result=fixture.api.rest_request('POST',path,{},token)
            self.assertEqual(status,200,result)
            self.assertEqual((result['processed'],result['visitType']),(1,'OVERSIZED'))
        finally:
            updates=["UPDATE SC_Data.ProductInventory SET quantity=0,quantityReserved=0 WHERE uid='" + inventory + "'", "UPDATE SC_Data.TDAInventoryBlock SET Active=0 WHERE ID='" + block + "'"]
            if run_id:
                updates += ["UPDATE SC_Data.TDAOrderPackage SET Status='CANCELLED' WHERE RunID='" + run_id + "'", "UPDATE SC_Data.TDASimulationEvent SET Status='CANCELLED' WHERE RunID='" + run_id + "' AND EventType IN ('CARRIER_REQUEST','CARRIER_VISIT')"]
            fixture.sql_batch(updates)

    def test_trigger_and_capacity_can_differ(self):
        status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-AUTO-DIFF-' + uuid.uuid4().hex, 'durationSeconds': 600, 'hourSeconds': 60}, token)
        self.assertEqual(status, 201, run)
        run_id = run['runId']
        status, config = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/settings', token=token)
        self.assertEqual(status, 200, config)
        config['configuration']['settings']['PICKUP_TRIGGER_KG']['value'] = '50'
        config['configuration']['settings']['PICKUP_CAPACITY_KG']['value'] = '100'
        snapshot = json.dumps(config['configuration'], separators=(',', ':')).replace("'", "''")
        package = uuid.uuid4().hex
        fixture.sql_batch(["UPDATE SC_Data.TDAGameRun SET SettingsSnapshot='" + snapshot + "' WHERE ID='" + run_id + "'", "INSERT INTO SC_Data.TDAOrderPackage (ID,RunID,OrderID,Status,WeightKg,CreatedAt) VALUES ('" + package + "','" + run_id + "','ORDER-" + package + "','PREPARING',60,CAST('" + run['simulatedStart'] + "' AS TIMESTAMP))"])
        try:
            path = '/game-runs/' + run_id + '/carrier-requests/automatic'
            status, result = fixture.api.rest_request('POST', path, {}, token)
            self.assertEqual(status, 200, result)
            self.assertEqual((result['processed'], result['visitType']), (1, 'STANDARD'))
            self.assertEqual(fixture.api.rest_request('POST', path, {}, token)[1]['processed'], 0)
        finally:
            fixture.sql_batch(["UPDATE SC_Data.TDAOrderPackage SET Status='CANCELLED' WHERE RunID='" + run_id + "'", "UPDATE SC_Data.TDASimulationEvent SET Status='CANCELLED' WHERE RunID='" + run_id + "' AND EventType IN ('CARRIER_REQUEST','CARRIER_VISIT')"])

    def test_threshold_commitments_and_oversized(self):
        status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-AUTO-CARRIER-' + uuid.uuid4().hex, 'durationSeconds': 600, 'hourSeconds': 60}, token)
        self.assertEqual(status, 201, run)
        run_id = run['runId']
        ids = [uuid.uuid4().hex for _ in range(4)]
        stamp = run['simulatedStart']
        fixture.sql_batch(["INSERT INTO SC_Data.TDAOrderPackage (ID,RunID,OrderID,Status,WeightKg,CreatedAt) VALUES ('" + item + "','" + run_id + "','ORDER-" + item + "','PREPARING'," + str(weight) + ",CAST('" + stamp + "' AS TIMESTAMP))" for item, weight in zip(ids, (90,100,60,101))])
        path = '/game-runs/' + run_id + '/carrier-requests'
        try:
            created = []
            for _ in range(3):
                status, result = fixture.api.rest_request('POST', path + '/automatic', {}, token)
                self.assertEqual(status, 200, result)
                self.assertEqual(result['processed'], 1)
                created.append(result)
            self.assertEqual([x['visitType'] for x in created].count('STANDARD'), 2)
            oversized = next(x for x in created if x['visitType'] == 'OVERSIZED')
            self.assertEqual(oversized['oversizedPackageId'], ids[3])
            self.assertEqual(fixture.api.rest_request('POST', path + '/automatic', {}, token)[1]['processed'], 0)
            for _ in range(3):
                status, sent = fixture.api.rest_request('POST', path + '/dispatch-due', {}, token)
                self.assertEqual(status, 200, sent)
                self.assertEqual(sent['processed'], 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDASimulationEvent WHERE RunID='" + run_id + "' AND EventType='CARRIER_VISIT' AND Payload LIKE '%\"visitType\":\"OVERSIZED\"%' AND Payload LIKE '%\"visitCost\":\"75%' AND Payload LIKE '%" + ids[3] + "%'") , 1)
            self.assertEqual(fixture.api.rest_request('POST', path + '/automatic', {}, token)[1]['processed'], 0)
        finally:
            fixture.sql_batch(["UPDATE SC_Data.TDAOrderPackage SET Status='CANCELLED' WHERE RunID='" + run_id + "'", "UPDATE SC_Data.TDASimulationEvent SET Status='CANCELLED' WHERE RunID='" + run_id + "' AND EventType IN ('CARRIER_REQUEST','CARRIER_VISIT')"])


if __name__ == '__main__':
    unittest.main()
