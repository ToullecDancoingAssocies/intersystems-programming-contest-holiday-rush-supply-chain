"""Exercise the REST import through the active SC production and verify SCO data."""
import importlib.util
import os
from pathlib import Path
import unittest
import uuid

spec = importlib.util.spec_from_file_location('fixture', Path(__file__).with_name('TDA-TestEnvironmentRest.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class ProductionImportRestTests(unittest.TestCase):
    def test_import_carrier(self):
        status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        before = fixture.sql_count("SELECT COUNT(*) FROM Ens.MessageHeader WHERE TargetConfigName='TDA.ImportOperation'")
        carrier = 'TDA-PROD-REST-' + uuid.uuid4().hex
        body = {'filename': 'carriers.csv', 'csv': 'ID,Name,Type,Status\n' + carrier + ',Production REST Test,Common,Active\n'}
        status, result = fixture.api.rest_request('POST', '/importation', body, login['access_token'])
        self.assertEqual(status, 200, result)
        after = fixture.sql_count("SELECT COUNT(*) FROM Ens.MessageHeader WHERE TargetConfigName='TDA.ImportOperation'")
        self.assertGreater(after, before)
        self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.Carrier WHERE uid='" + carrier + "' AND name='Production REST Test'"), 1)


if __name__ == '__main__':
    unittest.main()
