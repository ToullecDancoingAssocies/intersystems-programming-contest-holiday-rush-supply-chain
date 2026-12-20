"""Import the remaining contest CSVs in dependency order and verify each in SQL."""
import csv
import importlib.util
import json
import os
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('csv_import', ROOT / 'tests' / 'TDA-TestCsvImportation.py')
imports = importlib.util.module_from_spec(spec)
spec.loader.exec_module(imports)
spec = importlib.util.spec_from_file_location('fixture', ROOT / 'tests' / 'TDA-TestEnvironmentRest.py')
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class RemainingDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        status, login = imports.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER','TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD','TDA')})
        if status != 200:
            raise RuntimeError('Demo account login failed: HTTP ' + str(status))
        cls.token = login['access_token']
        cls.mapping = json.loads((ROOT / 'models' / 'TDA-import-mapping.json').read_text(encoding='utf-8'))


def make_test(filename):
    def test(self):
        path = ROOT / 'data' / filename
        content = path.read_text(encoding='utf-8-sig')
        with path.open(encoding='utf-8-sig', newline='') as stream:
            first = next(csv.DictReader(stream))
        config = self.mapping[filename]
        key = first[config['key_source']].replace("'", "''")
        status, result = imports.rest_request('POST', '/importation', {'filename':filename,'csv':content}, self.token)
        self.assertEqual(status, 200, (filename, status, result))
        self.assertEqual(result.get('status'), 'imported', result)
        sql = "SELECT COUNT(*) FROM " + config['table'] + " WHERE " + config.get('key_target','uid') + "='" + key + "'"
        self.assertEqual(fixture.sql_count(sql), 1, (filename, sql))
    return test


for index, filename in enumerate(imports.CSV_FILES[5:], 6):
    setattr(RemainingDataTests, 'test_{:02d}_{}'.format(index, filename.removesuffix('.csv')), make_test(filename))


if __name__ == '__main__':
    unittest.main(verbosity=2, failfast=True)
