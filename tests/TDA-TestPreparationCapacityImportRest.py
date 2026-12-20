"""Import an ISO date through REST and verify its actual IRIS date value."""
import importlib.util
import os
from pathlib import Path
import subprocess
import unittest
import uuid

spec = importlib.util.spec_from_file_location('fixture', Path(__file__).with_name('TDA-TestEnvironmentRest.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class PreparationCapacityImportTests(unittest.TestCase):
    def test_import_date_through_production(self):
        check = subprocess.run(['docker', 'exec', '-i', os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur'), 'iris', 'session', 'IRIS', '-U', 'SC'], input='WRITE "PRODUCTION=",$GET(^TDA.Config("ImportViaProduction")),!\nHALT\n', text=True, capture_output=True, timeout=30)
        self.assertIn('PRODUCTION=1', check.stdout, check.stdout + check.stderr)
        uid = 'TDA-DATE-' + uuid.uuid4().hex
        status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        content = 'ID,LocationId,Date,MaxAssortments,UoM,Source\n' + uid + ',LOC-WARE-001,2026-12-11,140,Assortment,Test\n'
        status, result = fixture.api.rest_request('POST', '/importation', {'filename':'preparationCapacity.csv', 'csv':content}, login['access_token'])
        self.assertEqual(status, 200, result)
        self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.PreparationCapacity WHERE uid='" + uid + "' AND capacityDate=CAST('2026-12-11' AS DATE) AND maxAssortments=140"), 1)


if __name__ == '__main__':
    unittest.main()
