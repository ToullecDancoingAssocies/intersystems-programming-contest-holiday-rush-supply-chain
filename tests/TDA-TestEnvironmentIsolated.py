"""Exercise the real sensor-to-inspection logic on one explicitly selected fixture lot."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import unittest
import uuid

spec = importlib.util.spec_from_file_location('fixture', Path(__file__).with_name('TDA-TestEnvironmentRest.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


def session(commands):
    container = os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur')
    output = subprocess.run(['docker','exec','-i',container,'iris','session','IRIS','-U','SC'], input='\n'.join(commands + ['HALT'])+'\n', text=True, capture_output=True, timeout=60)
    if output.returncode:
        raise AssertionError(output.stdout + output.stderr)
    return output.stdout


class IsolatedSensorTests(unittest.TestCase):
    def test_one_lot_both_sensors_and_automatic_inspection(self):
        container = os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur')
        subprocess.run(['docker','cp',str(Path(__file__).with_name('TDA-EnvironmentFixture.cls')),container + ':/tmp/TDA-EnvironmentFixture.cls'], check=True, capture_output=True)
        compiled = session(['SET s=$SYSTEM.OBJ.Load("/tmp/TDA-EnvironmentFixture.cls","ck") WRITE "LOAD=",$SYSTEM.Status.IsOK(s)," ",$SYSTEM.Status.GetErrorText(s),!'])
        self.assertIn('LOAD=1', compiled, compiled)
        suffix = uuid.uuid4().hex
        product, association, inventory = ('TDA-' + kind + '-' + suffix for kind in ('SENSOR','SENSORPS','SENSORINV'))
        reading = uuid.uuid4().hex
        fixture.sql_batch([
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + product + "','Isolated sensor test','EACH')",
            "INSERT INTO SC_Data.ProductSupplier (uid,productId,supplierId,unitPrice,currency,unitOfMeasure) VALUES ('" + association + "','" + product + "','ARSENAL',10,'USD','EACH')",
            "INSERT INTO SC_Data.TDAProductSupplierWeight (ProductSupplierID,UnitWeightKg,Source) VALUES ('" + association + "',2,'TEST')",
            "INSERT INTO SC_Data.ProductInventory (uid,productId,siteLocationId,locationNumber,quantity,quantityUom,lotNumber,expirationDate,storageDate) VALUES ('" + inventory + "','" + product + "','LOC-WARE-001','A-003',10,'EACH','TESTLOT',CAST('2035-01-01 00:00:00' AS TIMESTAMP),CAST('2026-01-01 00:00:00' AS TIMESTAMP))",
            "INSERT INTO SC_Data.TDAInventoryProvenance (InventoryID,ProductSupplierID,UnitWeightKg,UnitPrice,Currency,Source) VALUES ('" + inventory + "','" + association + "',2,10,'USD','TEST')",
            "INSERT INTO SC_Data.TDAItemEnvironmentPolicy (ID,ProductID,TemperatureMin,TemperatureMax,HumidityMin,HumidityMax,Severity,ExposureMinutes,DefinedBy) VALUES ('" + uuid.uuid4().hex + "','" + product + "',16,24,40,60,'ALERT',0,'TEST')",
        ])
        token, run_id = None, None
        try:
            status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
            self.assertEqual(status, 200, login)
            token = login['access_token']
            status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-SENSOR-' + suffix, 'durationSeconds': 600, 'hourSeconds': 60}, token)
            self.assertEqual(status, 201, run)
            run_id, stamp = run['runId'], run['simulatedStart']
            status, config = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/settings', token=token)
            self.assertEqual(status, 200, config)
            config['configuration']['settings']['HUMIDITY_LOSS_PROBABILITY']['value'] = '0'
            config['configuration']['settings']['HUMIDITY_REPAIR_PROBABILITY']['value'] = '0'
            snapshot = json.dumps(config['configuration'], separators=(',', ':')).replace("'", "''")
            fixture.sql_batch(["UPDATE SC_Data.TDAGameRun SET SettingsSnapshot='" + snapshot + "' WHERE ID='" + run_id + "'", "INSERT INTO SC_Data.TDAEnvironmentReading (ID,AreaID,ObservedAt,Temperature,Humidity,Source) VALUES ('" + reading + "','A',CAST('" + stamp + "' AS TIMESTAMP),30,80,'TEST')"])
            output = session(['TRY { WRITE "RESULT=",##class(TDA.EnvironmentFixture).Inspect("' + run_id + '","' + reading + '","' + inventory + '","' + stamp + '"),! } CATCH ex { WRITE "ERROR=",ex.DisplayString(),! }'])
            self.assertIn('RESULT=', output, output)
            result = json.loads(output.split('RESULT=',1)[1].splitlines()[0])
            self.assertEqual(result['first'][0], 1)
            self.assertEqual(result['second'][0], 0)
            event = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-inspection:' + inventory + ':' + reading).hex
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAInventoryBlock WHERE InventoryID='" + inventory + "' AND BlockType='ENVIRONMENT' AND Active=1"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAWarehouseTask WHERE RunID='" + run_id + "' AND SourceID='" + event + "' AND TaskType='ENV_INSPECTION' AND WeightKg=20"), 1)
            fixture.sql_batch(["UPDATE SC_Data.TDAWarehouseTask SET Status='WORK_DONE',ProgressFine=WeightKg,CompletedKg=WeightKg WHERE RunID='" + run_id + "' AND SourceID='" + event + "'"])
            status, outcome = fixture.api.rest_request('POST', '/game-runs/' + run_id + '/environment-inspections/process', {}, token)
            self.assertEqual(status, 200, outcome)
            self.assertEqual((outcome['stage'], outcome['good']), ('COMPLETE', 10))
        finally:
            updates = ["UPDATE SC_Data.ProductInventory SET quantity=0,quantityReserved=0 WHERE productId='" + product + "'", "UPDATE SC_Data.TDAInventoryBlock SET Active=0 WHERE InventoryID IN (SELECT uid FROM SC_Data.ProductInventory WHERE productId='" + product + "')"]
            if run_id:
                updates.append("UPDATE SC_Data.TDAWarehouseTask SET Status='CANCELLED' WHERE RunID='" + run_id + "'")
            fixture.sql_batch(updates)


if __name__ == '__main__':
    unittest.main()
