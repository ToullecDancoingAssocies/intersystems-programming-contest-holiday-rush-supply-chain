"""Read actual demo reference values through the REST API."""
import importlib.util
import os
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('csv_rest', Path(__file__).with_name('TDA-TestCsvImportation.py'))
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)


class WarehouseReferencesTests(unittest.TestCase):
    def test_reference_values(self):
        status, login = api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        for resource, minimum in (('areas', 3), ('cells', 300), ('receipt-statuses', 1), ('item-conditions', 1), ('receipt-reasons', 1)):
            with self.subTest(resource=resource):
                status, result = api.rest_request('GET', '/references/' + resource, token=token)
                self.assertEqual(status, 200, result)
                self.assertGreaterEqual(len(result['items']), minimum)
        status, result = api.rest_request('GET', '/references/not-a-reference', token=token)
        self.assertEqual(status, 404, result)


if __name__ == '__main__':
    unittest.main(verbosity=2)
