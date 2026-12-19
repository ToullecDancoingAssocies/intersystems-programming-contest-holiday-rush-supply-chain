"""Exercise environmental outcomes on uniquely scoped inventory without area readings."""
import importlib.util
import json
import os
from pathlib import Path
import unittest
import uuid

spec = importlib.util.spec_from_file_location('fixture', Path(__file__).with_name('TDA-TestEnvironmentRest.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class EnvironmentInspectionTests(unittest.TestCase):
    def test_outcomes_and_independent_blocks(self):
        for mode, loss, repair, expiry in (('good','0','0','2035-01-01'), ('loss','1','0','2035-01-01'), ('repair','0','1','2035-01-01'), ('repair-expired','0','1','2020-01-01'), ('mixed','.25','.25','2035-01-01')):
            with self.subTest(mode=mode):
                self.exercise(mode, loss, repair, expiry)

    def exercise(self, mode, loss, repair, expiry):
        suffix = uuid.uuid4().hex
        product, association, inventory = ('TDA-' + kind + '-' + suffix for kind in ('ENVOUT','ENVPS','ENVINV'))
        reading, block, independent, event, task = (uuid.uuid4().hex for _ in range(5))
        fixture.sql_batch([
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + product + "','Environmental outcome test','EACH')",
            "INSERT INTO SC_Data.ProductSupplier (uid,productId,supplierId,unitPrice,currency,unitOfMeasure) VALUES ('" + association + "','" + product + "','ARSENAL',10,'USD','EACH')",
            "INSERT INTO SC_Data.TDAProductSupplierWeight (ProductSupplierID,UnitWeightKg,Source) VALUES ('" + association + "',1,'TEST')",
            "INSERT INTO SC_Data.ProductInventory (uid,productId,siteLocationId,locationNumber,quantity,quantityUom,lotNumber,expirationDate,storageDate) VALUES ('" + inventory + "','" + product + "','LOC-WARE-001','A-003',10,'EACH','TESTLOT',CAST('" + expiry + " 00:00:00' AS TIMESTAMP),CAST('2026-01-01 00:00:00' AS TIMESTAMP))",
            "INSERT INTO SC_Data.TDAInventoryProvenance (InventoryID,ProductSupplierID,UnitWeightKg,UnitPrice,Currency,Source) VALUES ('" + inventory + "','" + association + "',1,10,'USD','TEST')",
        ])
        token, run_id = None, None
        try:
            status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
            self.assertEqual(status, 200, login)
            token = login['access_token']
            status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-ENVOUT-' + suffix, 'durationSeconds': 600, 'hourSeconds': 60}, token)
            self.assertEqual(status, 201, run)
            run_id = run['runId']
            status, config = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/settings', token=token)
            self.assertEqual(status, 200, config)
            config['configuration']['settings']['HUMIDITY_LOSS_PROBABILITY']['value'] = loss
            config['configuration']['settings']['HUMIDITY_REPAIR_PROBABILITY']['value'] = repair
            snapshot = json.dumps(config['configuration'], separators=(',', ':')).replace("'", "''")
            stamp = run['simulatedStart']
            payload = json.dumps({'inventoryId': inventory, 'productId': product, 'readingId': reading, 'quantity': '10', 'unitWeightKg': '1'}, separators=(',', ':'))
            fixture.sql_batch([
                "UPDATE SC_Data.TDAGameRun SET SettingsSnapshot='" + snapshot + "' WHERE ID='" + run_id + "'",
                "INSERT INTO SC_Data.TDAEnvironmentReading (ID,AreaID,ObservedAt,Temperature,Humidity,Source) VALUES ('" + reading + "','A',CAST('" + stamp + "' AS TIMESTAMP),40,80,'TEST')",
                "INSERT INTO SC_Data.TDAInventoryBlock (ID,InventoryID,BlockType,Active,Reason,ReadingID,ChangedAt) VALUES ('" + block + "','" + inventory + "','ENVIRONMENT',1,'OUT_OF_RANGE','" + reading + "',CAST('" + stamp + "' AS TIMESTAMP))",
                "INSERT INTO SC_Data.TDAInventoryBlock (ID,InventoryID,BlockType,Active,Reason,ReadingID,ChangedAt) VALUES ('" + independent + "','" + inventory + "','EXPIRATION',1,'TEST',NULL,CAST('" + stamp + "' AS TIMESTAMP))",
                "INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES ('" + event + "','" + run_id + "','ENVIRONMENT_INSPECTION',CAST('" + stamp + "' AS TIMESTAMP),'PENDING','" + payload + "')",
                "INSERT INTO SC_Data.TDAWarehouseTask (ID,RunID,RequestID,TaskType,SourceID,WeightKg,CompletedKg,ProgressFine,Status,CreatedAt) VALUES ('" + task + "','" + run_id + "','" + task + "','ENV_INSPECTION','" + event + "',10,10,10,'WORK_DONE',CAST('" + stamp + "' AS TIMESTAMP))",
            ])
            path = '/game-runs/' + run_id + '/environment-inspections/process'
            status, result = fixture.api.rest_request('POST', path, {}, token)
            self.assertEqual(status, 200, result)
            self.assertEqual(result['processed'], 1, result)
            self.assertEqual(result['good'] + result['repair'] + result['lost'] + result['repairExpired'], 10)
            if mode == 'good':
                self.assertEqual((result['good'], result['stage']), (10, 'COMPLETE'))
            if mode == 'loss':
                self.assertEqual((result['lost'], result['stage']), (10, 'COMPLETE'))
            if mode == 'repair':
                self.assertEqual((result['repair'], result['stage']), (10, 'REPAIR'))
            if mode == 'repair-expired':
                self.assertEqual((result['repairExpired'], result['stage']), (10, 'COMPLETE'))
            if result['good']:
                good_id = result['goodInventoryId']
                self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.ProductInventory i JOIN SC_Data.TDAInventoryProvenance p ON p.InventoryID=i.uid WHERE i.uid='" + good_id + "' AND i.lotNumber='TESTLOT' AND p.SourceInventoryID='" + inventory + "'"), 1)
                self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAInventoryBlock WHERE InventoryID='" + good_id + "' AND BlockType='EXPIRATION' AND Active=1"), 1)
            lost_total = result['lost'] + result['repairExpired']
            self.assertEqual(fixture.sql_count("SELECT COALESCE(SUM(quantity),0) FROM SC_Data.InventoryLoss WHERE inventoryRecordId='" + inventory + "' AND reason IN ('ENVIRONMENT_DAMAGE','ENV_REPAIR_EXPIRED')"), lost_total)
            self.assertEqual(fixture.sql_count("SELECT COALESCE(SUM(quantity),0) FROM SC_Data.ProductInventory WHERE productId='" + product + "'"), 10-lost_total)
            self.assertEqual(fixture.api.rest_request('POST', path, {}, token)[1]['processed'], 0)
            if result['repair']:
                repair_task = result['repairTaskId']
                fixture.sql_batch(["UPDATE SC_Data.TDAWarehouseTask SET Status='WORK_DONE',ProgressFine=WeightKg,CompletedKg=WeightKg WHERE ID='" + repair_task + "'"])
                status, repaired = fixture.api.rest_request('POST', path, {}, token)
                self.assertEqual(status, 200, repaired)
                self.assertEqual(repaired['stage'], 'COMPLETE')
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAInventoryBlock WHERE ID='" + block + "' AND Active=0"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAInventoryBlock WHERE ID='" + independent + "' AND Active=1"), 1)
        finally:
            updates = ["UPDATE SC_Data.ProductInventory SET quantity=0,quantityReserved=0 WHERE productId='" + product + "'", "UPDATE SC_Data.TDAInventoryBlock SET Active=0 WHERE InventoryID IN (SELECT uid FROM SC_Data.ProductInventory WHERE productId='" + product + "')"]
            if run_id:
                updates += ["UPDATE SC_Data.TDAWarehouseTask SET Status='CANCELLED' WHERE RunID='" + run_id + "'", "UPDATE SC_Data.TDASimulationEvent SET Status='CANCELLED' WHERE ID='" + event + "'"]
            fixture.sql_batch(updates)


if __name__ == '__main__':
    unittest.main()
