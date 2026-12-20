"""Verify browser polling acknowledges only its isolated real IRIS alert."""
import importlib.util
import os
from pathlib import Path
import subprocess
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('fixture', ROOT / 'tests' / 'TDA-TestEnvironmentRest.py')
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class FrontendAlertTests(unittest.TestCase):
    def test_isolated_alert_is_displayed_and_retained(self):
        suffix = uuid.uuid4().hex
        product, alert = 'TDA-UIALERT-' + suffix, uuid.uuid4().hex
        message = 'Isolated UI alert ' + suffix
        fixture.sql_batch([
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + product + "','UI alert fixture','EACH')",
            "INSERT INTO SC_Data.TDAAlert (ID,AlertType,ProductID,Message,CreatedAt) VALUES ('" + alert + "','STOCK_SHORTAGE','" + product + "','" + message + "',CURRENT_TIMESTAMP)",
        ])
        env = dict(os.environ, TDA_UI_ALERT_PRODUCT=product, TDA_UI_ALERT_MESSAGE=message)
        result = subprocess.run(['node', str(ROOT / 'tests' / 'TDA-TestFrontend.cjs')], env=env, text=True, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAAlert WHERE ID='" + alert + "' AND CommunicatedAt IS NOT NULL"), 1)


if __name__ == '__main__':
    unittest.main()
