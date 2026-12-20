"""Play one isolated product through the real engine, employees and carrier."""
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('fixture', ROOT / 'tests' / 'TDA-TestEnvironmentRest.py')
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class CompleteGameEngineTests(unittest.TestCase):
    def test_customer_order_is_collected_and_costed(self):
        suffix = uuid.uuid4().hex
        product, association, inventory = ('TDA-' + kind + '-' + suffix for kind in ('FULL', 'FULLPS', 'FULLINV'))
        fixture.sql_batch([
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + product + "','Full game fixture','EACH')",
            "INSERT INTO SC_Data.TDAProductSalePrice (ProductID,UnitPrice,Currency,Source) VALUES ('" + product + "',150,'USD','TEST')",
            "INSERT INTO SC_Data.ProductSupplier (uid,productId,supplierId,unitPrice,currency,unitOfMeasure) VALUES ('" + association + "','" + product + "','ARSENAL',100,'USD','EACH')",
            "INSERT INTO SC_Data.TDAProductSupplierWeight (ProductSupplierID,UnitWeightKg,Source) VALUES ('" + association + "',8,'TEST')",
            "INSERT INTO SC_Data.ProductInventory (uid,productId,siteLocationId,locationNumber,quantity,quantityUom,lotNumber,expirationDate,storageDate) VALUES ('" + inventory + "','" + product + "','LOC-WARE-001','A-003',2,'EACH','TEST',CAST('2035-01-01 00:00:00' AS TIMESTAMP),CAST('2026-01-01 00:00:00' AS TIMESTAMP))",
            "INSERT INTO SC_Data.TDAInventoryProvenance (InventoryID,ProductSupplierID,UnitWeightKg,UnitPrice,Currency,Source) VALUES ('" + inventory + "','" + association + "',8,100,'USD','TEST')",
        ])
        token = run_id = process = None
        game = {'game': {'id': 'TDA-FULL-' + suffix, 'simulatedStart': 'current-date-time', 'realDurationSeconds': 80, 'simulatedHourDurationSeconds': 1},
                'events': [{'id': 'customer', 'type': 'customer_order', 'sendStep': 3, 'requestedDeliveryStep': 50,
                            'customerId': 'DAVOUT', 'lines': [{'productId': product, 'quantity': 1}]}]}
        try:
            status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
            self.assertEqual(status, 200, login)
            token = login['access_token']
            with tempfile.TemporaryDirectory(prefix='tda-full-game-') as directory:
                game_path = Path(directory) / 'TDA-test.game'
                game_path.write_text(json.dumps(game), encoding='utf-8')
                env = dict(os.environ)
                env.setdefault('TDA_TEST_PASSWORD', 'TDA')
                process = subprocess.Popen([sys.executable, str(ROOT / 'src' / 'TDA-SimulationEngine.py'), str(game_path), '--expiration-inventory-id', inventory], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, bufsize=1)
                first = process.stdout.readline()
                match = re.search(r'runId=([0-9a-f]{32})', first)
                self.assertIsNotNone(match, first)
                run_id = match.group(1)
                status, config = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/settings', token=token)
                self.assertEqual(status, 200, config)
                settings = config['configuration']['settings']
                settings['ABSENCE_BASE_PROBABILITY']['value'] = '0'
                settings['ABSENCE_INCREASE_PER_OVERTIME_HOUR']['value'] = '0'
                settings['PICKUP_TRIGGER_KG']['value'] = '8'
                snapshot = json.dumps(config['configuration'], separators=(',', ':')).replace("'", "''")
                fixture.sql_batch(["UPDATE SC_Data.TDAGameRun SET SettingsSnapshot='" + snapshot + "' WHERE ID='" + run_id + "'"])
                output, _ = process.communicate(timeout=110)
                self.assertEqual(process.returncode, 0, first + output)
                self.assertIn('packages handed over', output, output)
                self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAOrderPackage WHERE RunID='" + run_id + "' AND Status='SHIPPED'"), 1, output)
                self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.ProductInventory WHERE uid='" + inventory + "' AND quantity=1 AND quantityReserved=0"), 1)
                status, finance = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/financials', token=token)
                self.assertEqual(status, 200, finance)
                self.assertTrue(finance['complete'], finance)
                self.assertEqual(finance['totals']['revenue'], '150.00')
                self.assertEqual(finance['totals']['goodsSoldCost'], '100.00')
                self.assertIsNotNone(finance['totals']['profit'])
                if os.environ.get('TDA_TEST_BROWSER_FRONTEND') == '1':
                    browser_env = dict(os.environ, TDA_UI_RUN_ID=run_id, TDA_UI_FINANCE_REVENUE='150.00')
                    browser = subprocess.run(['node', str(ROOT / 'tests' / 'TDA-TestFrontend.cjs')], env=browser_env, text=True, capture_output=True, timeout=60)
                    self.assertEqual(browser.returncode, 0, browser.stdout + browser.stderr)
        finally:
            if process and process.poll() is None:
                process.terminate()
                process.wait(timeout=10)
            updates = ["UPDATE SC_Data.ProductInventory SET quantity=0,quantityReserved=0 WHERE uid='" + inventory + "'"]
            if run_id:
                updates += ["UPDATE SC_Data.TDAOrderPackage SET Status='CANCELLED' WHERE RunID='" + run_id + "'", "UPDATE SC_Data.TDAWarehouseTask SET Status='CANCELLED' WHERE RunID='" + run_id + "'", "UPDATE SC_Data.SalesOrder SET orderStatus='Cancelled' WHERE uid IN (SELECT ID FROM SC_Data.TDAGameOrder WHERE RunID='" + run_id + "')"]
            fixture.sql_batch(updates)
            if token:
                fixture.api.rest_request('POST', '/reservations/reconcile', {}, token)


if __name__ == '__main__':
    unittest.main()
