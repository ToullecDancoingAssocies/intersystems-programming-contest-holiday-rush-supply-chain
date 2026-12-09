"""Exercise the next-lot endpoint against the actual loaded inventory."""
from datetime import date, datetime, timedelta
import importlib.util
import os
from pathlib import Path
import subprocess
import unittest

spec = importlib.util.spec_from_file_location('csv_rest', Path(__file__).with_name('TDA-TestCsvImportation.py'))
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)


class NextLotTests(unittest.TestCase):
    def test_next_lot(self):
        status, login = api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        status, item = api.rest_request('GET', '/next-expiring-lot/PART-FIR/2026-12-11', token=token)
        self.assertEqual(status, 200, item)
        self.assertEqual(item['productId'], 'PART-FIR')
        self.assertGreater(item['availableQuantity'], 0)
        self.assertGreater(datetime.fromisoformat(item['expirationDate']).date(), date(2026, 12, 11) + timedelta(days=21))
        sql = ("SELECT TOP 1 uid FROM SC_Data.ProductInventory WHERE productId='PART-FIR' "
               "AND expirationDate >= '2027-01-02' AND quantity-COALESCE(quantityReserved,0)>0 "
               "AND (status IS NULL OR status='') ORDER BY expirationDate, uid")
        command = 'SET r=##class(%SQL.Statement).%ExecDirect(,"' + sql + '") IF r.%Next() { WRITE "EXPECTED_LOT=",r.%Get("uid"),! } ELSE { WRITE "SQL_ERROR=",r.%Message,! }'
        result = subprocess.run(['docker', 'exec', '-i', os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur'),
                                 'iris', 'session', os.environ.get('TDA_IRIS_INSTANCE', 'IRIS'),
                                 '-U', os.environ.get('TDA_IRIS_NAMESPACE', 'SC')],
                                input=command + '\nHALT\n', text=True, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('EXPECTED_LOT=' + item['inventoryId'], result.stdout)
        status, result = api.rest_request('GET', '/next-expiring-lot/PART-FIR/not-a-date', token=token)
        self.assertEqual(status, 400, result)
        status, result = api.rest_request('GET', '/next-expiring-lot/UNKNOWN-PRODUCT/2026-12-11', token=token)
        self.assertEqual(status, 404, result)


if __name__ == '__main__':
    unittest.main(verbosity=2)
