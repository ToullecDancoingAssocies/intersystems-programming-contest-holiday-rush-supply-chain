"""Run the actual game engine and verify an externally simulated supplier dispatch."""
from datetime import datetime, timedelta
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('fixture', Path(__file__).with_name('TDA-TestEnvironmentRest.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class SupplierEngineTests(unittest.TestCase):
    def test_engine_dispatches_due_order(self):
        clock = subprocess.run(['docker', 'exec', os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur'),
                                'date', '+%H:%M'], text=True, capture_output=True, timeout=15, check=True).stdout.strip()
        if clock >= '23:45':
            self.skipTest('Avoid an area-wide expiration check crossing midnight on shared stock')
        suffix = uuid.uuid4().hex
        product = 'TDA-ENGINE-' + suffix
        fixture.sql_batch(["INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + product + "','Engine test','EACH')"])
        game = {'game': {'id': 'TDA-ENGINE-' + suffix, 'simulatedStart': 'current-date-time',
                         'realDurationSeconds': 12, 'simulatedHourDurationSeconds': 60},
                'events': [{'id': 'test-order', 'type': 'customer_order', 'sendStep': .1,
                            'requestedDeliveryStep': .2, 'customerId': 'DAVOUT',
                            'lines': [{'productId': product, 'quantity': 1}]}]}
        status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        run_id = supplier_order = None
        process = None
        with tempfile.TemporaryDirectory(prefix='tda-engine-test-') as directory:
            game_path = Path(directory) / 'TDA-test.game'
            game_path.write_text(json.dumps(game), encoding='utf-8')
            env = dict(os.environ)
            env.setdefault('TDA_TEST_PASSWORD', 'TDA')
            try:
                process = subprocess.Popen([sys.executable, str(ROOT / 'src' / 'TDA-SimulationEngine.py'), str(game_path)],
                                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, bufsize=1)
                first = process.stdout.readline()
                match = re.search(r'runId=([0-9a-f]{32})', first)
                self.assertIsNotNone(match, first)
                run_id = match.group(1)
                status, details = fixture.api.rest_request('GET', '/game-runs/' + run_id, token=token)
                self.assertEqual(status, 200, details)
                scheduled = (datetime.fromisoformat(details['simulatedNow']) + timedelta(minutes=2)).strftime('%Y-%m-%d %H:%M:%S')
                payload = {'requestId': 'engine-' + suffix, 'productId': 'PART-AID', 'supplierId': 'ARSENAL',
                           'unit': 'EACH', 'quantity': 3, 'scheduledAt': scheduled}
                status, order = fixture.api.rest_request('POST', '/game-runs/' + run_id + '/supplier-orders', payload, token)
                self.assertEqual(status, 201, order)
                supplier_order = order['orderId']
                delivery_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-supplier-delivery:' + order['eventId']).hex
                deadline = time.monotonic() + 6
                while time.monotonic() < deadline:
                    if fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDASimulationEvent WHERE ID='" + delivery_id + "' AND Status='PENDING'"):
                        break
                    time.sleep(.2)
                else:
                    self.fail('Game engine did not schedule the supplier delivery')
                # Shorten only this fixture's supplier transit to keep the test brief.
                arrival = (datetime.fromisoformat(details['simulatedNow']) + timedelta(minutes=5)).strftime('%Y-%m-%d %H:%M:%S')
                fixture.sql_batch(["UPDATE SC_Data.TDASimulationEvent SET ScheduledAt=CAST('" + arrival + "' AS TIMESTAMP) WHERE ID='" + delivery_id + "'"])
                remainder, _ = process.communicate(timeout=30)
                self.assertEqual(process.returncode, 0, first + remainder)
                self.assertIn('Supplier order ' + supplier_order + ' sent', remainder)
                self.assertIn('waiting for reception', remainder)
                self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDASimulationEvent WHERE RunID='" + run_id + "' AND EventType='SUPPLIER_ORDER' AND Status='COMPLETED'"), 1)
                self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDASimulationEvent WHERE RunID='" + run_id + "' AND EventType='SUPPLIER_DELIVERY' AND Status='COMPLETED'"), 1)
                self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDASimulationEvent WHERE RunID='" + run_id + "' AND EventType='RECEIVING_WAIT' AND Status='PENDING'"), 1)
            finally:
                if process and process.poll() is None:
                    process.terminate()
                    process.wait(timeout=10)
                updates = ["UPDATE SC_Data.ProductInventory SET quantity=0,quantityReserved=0,locationNumber=NULL WHERE productId='" + product + "'"]
                if run_id:
                    updates.append("UPDATE SC_Data.SalesOrder SET orderStatus='Cancelled' WHERE uid IN (SELECT ID FROM SC_Data.TDAGameOrder WHERE RunID='" + run_id + "')")
                    updates.append("UPDATE SC_Data.SupplyShipment SET status='Cancelled' WHERE uid IN (SELECT l.supplyShipmentId FROM SC_Data.SupplyShipmentLine l WHERE l.purchaseOrderId='" + (supplier_order or '') + "')")
                    updates.append("UPDATE SC_Data.TDASimulationEvent SET Status='CANCELLED' WHERE RunID='" + run_id + "' AND EventType IN ('SUPPLIER_ORDER','SUPPLIER_DELIVERY','RECEIVING_WAIT')")
                if supplier_order:
                    updates.append("UPDATE SC_Data.PurchaseOrder SET orderStatus='Cancelled' WHERE uid='" + supplier_order + "'")
                fixture.sql_batch(updates)
                fixture.api.rest_request('GET', '/alerts?productId=' + product, token=token)
                fixture.api.rest_request('POST', '/reservations/reconcile', {}, token)


if __name__ == '__main__':
    unittest.main()
