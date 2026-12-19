"""Real IRIS/REST test; creates uniquely named products, stock and alerts that remain in SC."""
import importlib.util
from datetime import datetime, timedelta
import os
from pathlib import Path
import subprocess
import unittest
import uuid

spec = importlib.util.spec_from_file_location('csv_rest', Path(__file__).with_name('TDA-TestCsvImportation.py'))
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)


def sql_batch(statements):
    commands = ['TSTART', 'SET failed=0']
    for sql in statements:
        escaped = sql.replace('"', '""')
        commands.append('IF \'failed { SET r=##class(%SQL.Statement).%ExecDirect(,"' + escaped + '") '
                        'IF r.%SQLCODE<0 { SET failed=1 WRITE "SQL_ERROR|",r.%SQLCODE,"|",r.%Message,! } }')
    commands += ['IF failed TROLLBACK', "IF 'failed TCOMMIT", 'IF failed WRITE "FIXTURE_FAILED",!', "IF 'failed WRITE \"FIXTURE_OK\",!", 'HALT']
    result = subprocess.run(['docker', 'exec', '-i', os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur'),
                             'iris', 'session', os.environ.get('TDA_IRIS_INSTANCE', 'IRIS'),
                             '-U', os.environ.get('TDA_IRIS_NAMESPACE', 'SC')],
                            input='\n'.join(commands) + '\n', text=True, capture_output=True, timeout=120)
    if result.returncode or 'FIXTURE_OK' not in result.stdout:
        raise AssertionError(result.stdout + result.stderr)


def sql_count(sql):
    escaped = sql.replace('"', '""')
    command = 'SET r=##class(%SQL.Statement).%ExecDirect(,"' + escaped + '") IF r.%Next() WRITE "TDA_COUNT=",r.%GetData(1),!\nHALT\n'
    result = subprocess.run(['docker', 'exec', '-i', os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur'),
                             'iris', 'session', os.environ.get('TDA_IRIS_INSTANCE', 'IRIS'),
                             '-U', os.environ.get('TDA_IRIS_NAMESPACE', 'SC')],
                            input=command, text=True, capture_output=True, timeout=60)
    if result.returncode or 'TDA_COUNT=' not in result.stdout:
        raise AssertionError(result.stdout + result.stderr)
    return int(result.stdout.split('TDA_COUNT=', 1)[1].splitlines()[0].strip())


class EnvironmentRestTests(unittest.TestCase):
    def test_temperature_humidity_expiration_and_independent_blocks(self):
        existing = sql_count("SELECT COUNT(*) FROM SC_Data.ProductInventory i JOIN SC_Data.TDAStorageCell c ON c.ID=i.locationNumber WHERE c.AreaID IN ('A','B') AND i.quantity>0")
        if existing:
            self.skipTest('A/B contain physical stock; the area-wide test must run in an isolated instance')
        suffix = uuid.uuid4().hex
        product = 'TDA-ENV-' + suffix
        unconfigured = 'TDA-ENV-UNKNOWN-' + suffix
        both_product = 'TDA-ENV-BOTH-' + suffix
        inv_a, inv_b, inv_sample, inv_unknown, inv_both = ('TDA-INV-' + x + '-' + suffix for x in ('A', 'B', 'S', 'U', 'X'))
        sql_batch([
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + product + "','Environment test product','EACH')",
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + unconfigured + "','Environment missing policy test','EACH')",
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + both_product + "','Environment combined excursion test','EACH')",
            "INSERT INTO SC_Data.TDAAlert (ID,AlertType,ProductID,Message,CreatedAt,CommunicatedAt) VALUES ('TDA-OLD-ALERT-" + suffix + "','STOCK_SHORTAGE','" + product + "','Previously communicated shortage',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)",
            *["INSERT INTO SC_Data.ProductInventory (uid,productId,siteLocationId,locationNumber,quantity,quantityUom,lotNumber,expirationDate,storageDate) VALUES ('" + iid + "','" + pid + "','LOC-WARE-001','" + cell + "'," + str(qty) + ",'EACH','TEST-LOT'," + ("NULL" if pid == unconfigured else "CAST('2035-01-01 00:00:00' AS TIMESTAMP)") + ",CAST('" + ('2025-01-01' if cell.startswith('A-') else '2025-01-02') + " 00:00:00' AS TIMESTAMP))"
              for iid, pid, cell, qty in ((inv_a, product, 'A-001', 10), (inv_b, product, 'B-001', 8), (inv_sample, product, 'SAMPLE-001', 4), (inv_unknown, unconfigured, 'B-002', 5), (inv_both, both_product, 'A-002', 2))],
        ])
        self.addCleanup(sql_batch, ["UPDATE SC_Data.ProductInventory SET locationNumber=NULL,quantity=0,quantityReserved=0 WHERE uid IN ('" + "','".join((inv_a, inv_b, inv_sample, inv_unknown, inv_both)) + "')"])
        status, login = api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        self.addCleanup(self._communicate_fixture_alerts, (product, unconfigured, both_product), token)
        status, run = api.rest_request('POST', '/game-runs', {'gameId': 'environment-integration-' + suffix, 'durationSeconds': 600, 'hourSeconds': 60}, token)
        self.assertEqual(status, 201, run)
        policy = {'temperatureMin': 16, 'temperatureMax': 24, 'humidityMin': 40, 'humidityMax': 60}
        status, result = api.rest_request('PUT', '/environment-policies/' + product, policy, token)
        self.assertEqual(status, 200, result)
        status, stored_policy = api.rest_request('GET', '/environment-policies/' + product, token=token)
        self.assertEqual(status, 200, stored_policy)
        self.assertEqual(float(stored_policy['policy']['temperatureMax']), 24)
        status, item = api.rest_request('GET', '/next-expiring-lot/' + product + '/2026-12-19', token=token)
        self.assertEqual(status, 200, item)
        self.assertEqual(item['inventoryId'], inv_a)
        status, item = api.rest_request('GET', '/next-expiring-lot/' + product + '/2035-01-01', token=token)
        self.assertEqual(status, 200, item)
        self.assertEqual(item['inventoryId'], inv_a)
        status, item = api.rest_request('GET', '/next-expiring-lot/' + product + '/2035-01-02', token=token)
        self.assertEqual(status, 404, item)
        order = {'event': {'id': 'environment-order-' + suffix, 'type': 'customer_order', 'sendStep': 0,
                           'requestedDeliveryStep': 1, 'customerId': 'DAVOUT',
                           'lines': [{'productId': product, 'quantity': 12}]}}
        status, created = api.rest_request('POST', '/game-runs/' + run['runId'] + '/orders', order, token)
        self.assertEqual(status, 201, created)
        self.addCleanup(sql_batch, ["UPDATE SC_Data.SalesOrder SET orderStatus='Cancelled' WHERE uid='" + created['orderId'] + "'"])

        reading = {'readingId': 'TDA-READ-A-' + suffix, 'runId': run['runId'], 'areaId': 'A',
                   'observedAt': run['simulatedStart'], 'temperature': 25, 'humidity': 50, 'source': 'integration-test'}
        edge = dict(reading, readingId='TDA-READ-EDGE-' + suffix, temperature=24, humidity=60)
        status, result = api.rest_request('POST', '/environment-readings', edge, token)
        self.assertEqual(status, 201, result)
        self.assertEqual(result['newBlocks'], 0)
        status, result = api.rest_request('POST', '/environment-readings', reading, token)
        self.assertEqual(status, 201, result)
        self.assertEqual(result['newBlocks'], 1)
        status, readings = api.rest_request('GET', '/environment-readings?areaId=A', token=token)
        self.assertEqual(status, 200, readings)
        self.assertTrue(any(x['id'] == reading['readingId'] for x in readings['readings']))
        status, invalid_area = api.rest_request('GET', '/environment-readings?areaId=SAMPLE', token=token)
        self.assertEqual(status, 400, invalid_area)
        status, duplicate = api.rest_request('POST', '/environment-readings', reading, token)
        self.assertEqual(status, 200, duplicate)
        self.assertTrue(duplicate['duplicate'])
        changed = dict(reading, humidity=51)
        status, conflict = api.rest_request('POST', '/environment-readings', changed, token)
        self.assertEqual(status, 409, conflict)
        older = dict(reading, readingId='TDA-READ-OLD-' + suffix,
                     observedAt=(datetime.fromisoformat(run['simulatedStart']) - timedelta(seconds=1)).strftime('%Y-%m-%d %H:%M:%S'))
        status, result = api.rest_request('POST', '/environment-readings', older, token)
        self.assertEqual(status, 409, result)
        status, result = api.rest_request('PUT', '/environment-policies/' + both_product, policy, token)
        self.assertEqual(status, 200, result)
        both = dict(reading, readingId='TDA-READ-BOTH-' + suffix, humidity=70)
        status, result = api.rest_request('POST', '/environment-readings', both, token)
        self.assertEqual(status, 201, result)
        self.assertEqual(result['newBlocks'], 1)
        status, both_blocks = api.rest_request('GET', '/inventory/' + inv_both + '/blocks', token=token)
        self.assertEqual(status, 200, both_blocks)
        self.assertEqual({x['type'] for x in both_blocks['blocks'] if x['active']}, {'ENVIRONMENT'})
        status, item = api.rest_request('GET', '/next-expiring-lot/' + product + '/2026-12-19', token=token)
        self.assertEqual(status, 404, item)
        status, b_blocks = api.rest_request('GET', '/inventory/' + inv_b + '/blocks', token=token)
        self.assertEqual(status, 200, b_blocks)
        self.assertFalse(any(x['active'] for x in b_blocks['blocks']))
        self.assertEqual(sql_count("SELECT COUNT(*) FROM SC_Data.TDAAlert WHERE ProductID='" + product + "' AND AlertType='STOCK_SHORTAGE' AND CommunicatedAt IS NULL"), 1)

        reading_b = dict(reading, readingId='TDA-READ-B-' + suffix, areaId='B', humidity=70, temperature=20)
        status, result = api.rest_request('POST', '/environment-readings', reading_b, token)
        self.assertEqual(status, 201, result)
        self.assertEqual(result['newBlocks'], 1)
        self.assertIn(unconfigured, result['missingPolicies'])
        status, result = api.rest_request('GET', '/inventory/' + inv_unknown + '/blocks', token=token)
        self.assertEqual(status, 200, result)
        self.assertTrue(any(x['type'] == 'ENV_POLICY' and x['active'] for x in result['blocks']))
        status, result = api.rest_request('GET', '/next-expiring-lot/' + product + '/2026-12-19', token=token)
        self.assertEqual(status, 404, result)
        status, result = api.rest_request('PUT', '/environment-policies/' + unconfigured, policy, token)
        self.assertEqual(status, 200, result)
        normal_b = dict(reading_b, readingId='TDA-READ-NORMAL-' + suffix, humidity=50)
        status, result = api.rest_request('POST', '/environment-readings', normal_b, token)
        self.assertEqual(status, 201, result)
        status, b_blocks = api.rest_request('GET', '/inventory/' + inv_b + '/blocks', token=token)
        self.assertEqual(status, 200, b_blocks)
        self.assertTrue(any(x['type'] == 'ENVIRONMENT' and x['active'] for x in b_blocks['blocks']))
        invalid_reading = dict(reading, readingId='TDA-READ-SAMPLE-' + suffix, areaId='SAMPLE')
        status, result = api.rest_request('POST', '/environment-readings', invalid_reading, token)
        self.assertEqual(status, 400, result)
        status, blocks = api.rest_request('GET', '/inventory/' + inv_unknown + '/blocks', token=token)
        self.assertEqual(status, 200, blocks)
        self.assertFalse(any(x['active'] for x in blocks['blocks']))
        status, result = api.rest_request('POST', '/inventory/expiration-check', {'inventoryId': inv_unknown, 'asOf': '2026-12-19'}, token)
        self.assertEqual(status, 200, result)
        self.assertEqual(result['newBlocks'], 1)
        status, blocks = api.rest_request('GET', '/inventory/' + inv_unknown + '/blocks', token=token)
        self.assertEqual(status, 200, blocks)
        self.assertTrue(any(x['type'] == 'EXPIRATION' and x['active'] and x['reason'] == 'MISSING_EXPIRATION' for x in blocks['blocks']))
        status, result = api.rest_request('PUT', '/inventory/' + inv_unknown + '/expiration', {'expirationDate': '2035-01-01', 'asOf': '2026-12-19'}, token)
        self.assertEqual(status, 200, result)
        self.assertFalse(result['expirationBlocked'])

        status, result = api.rest_request('POST', '/inventory/expiration-check', {'inventoryId': inv_a, 'asOf': '2035-01-01'}, token)
        self.assertEqual(status, 200, result)
        self.assertEqual(result['newBlocks'], 0)
        status, result = api.rest_request('POST', '/inventory/expiration-check', {'inventoryId': inv_a, 'asOf': '2036-01-02'}, token)
        self.assertEqual(status, 200, result)
        status, blocks = api.rest_request('GET', '/inventory/' + inv_a + '/blocks', token=token)
        self.assertEqual(status, 200, blocks)
        self.assertEqual({x['type'] for x in blocks['blocks'] if x['active']}, {'ENVIRONMENT', 'EXPIRATION'})
        status, result = api.rest_request('PUT', '/inventory/' + inv_a + '/expiration', {'expirationDate': '2037-01-01', 'asOf': '2036-01-02'}, token)
        self.assertEqual(status, 200, result)
        status, blocks = api.rest_request('GET', '/inventory/' + inv_a + '/blocks', token=token)
        self.assertEqual(status, 200, blocks)
        active = {x['type'] for x in blocks['blocks'] if x['active']}
        self.assertEqual(active, {'ENVIRONMENT'})
        self.assertEqual(sql_count("SELECT COUNT(*) FROM SC_Data.TDAInventoryBlock WHERE InventoryID='" + inv_a + "' AND BlockType='EXPIRATION' AND ReadingID IS NULL"), 1)
        self.assertEqual(sql_count("SELECT COUNT(*) FROM SC_Data.TDASimulationEvent WHERE RunID='" + run['runId'] + "' AND EventType='ENVIRONMENT_INSPECTION' AND Status='PENDING'"), 3)
        self.assertEqual(sql_count("SELECT COUNT(*) FROM SC_Data.TDAInventoryBlock WHERE InventoryID='" + inv_sample + "' AND Active=1"), 0)
        self.assertEqual(sql_count("SELECT COUNT(*) FROM SC_Data.ProductInventory WHERE uid='" + inv_a + "' AND quantity=10 AND CAST(expirationDate AS DATE)=CAST('2037-01-01' AS DATE)"), 1)
        status, alerts = api.rest_request('GET', '/alerts?type=ENVIRONMENT&productId=' + product, token=token)
        self.assertEqual(status, 200, alerts)
        self.assertEqual(len(alerts['alerts']), 2)
        status, again = api.rest_request('GET', '/alerts?type=ENVIRONMENT&productId=' + product, token=token)
        self.assertEqual(status, 200, again)
        self.assertEqual(again['alerts'], [])
        self.assertEqual(sql_count("SELECT COUNT(*) FROM SC_Data.TDAAlert WHERE ProductID='" + product + "' AND AlertType='ENVIRONMENT' AND CommunicatedAt IS NOT NULL"), 2)
        print('Persistent environment test product:', product)

    def _communicate_fixture_alerts(self, products, token):
        for product in products:
            status, result = api.rest_request('GET', '/alerts?productId=' + product, token=token)
            self.assertEqual(status, 200, result)


if __name__ == '__main__':
    unittest.main(verbosity=2)
