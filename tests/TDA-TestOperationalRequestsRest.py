"""Exercise IRIS operational request endpoints and verify persisted requests."""
import importlib.util
import os
from pathlib import Path
import unittest
import uuid

def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(filename))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

api = load('csv_rest', 'TDA-TestCsvImportation.py')
demo = load('demo_seed', 'TDA-TestDemoSeed.py')


class OperationalRequestRestTests(unittest.TestCase):
    def test_operational_requests_are_recorded(self):
        status, login = api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        for endpoint, kind, body in (('/pickup-requests', 'PICKUP', {'pickupDate': '2026-12-10', 'packageCount': 3}),
                                     ('/stockout-alerts', 'STOCKOUT', {'productId': 'PART-FIR'})):
            body['requestId'] = 'TEST-' + uuid.uuid4().hex
            status, response = api.rest_request('POST', endpoint, body, token)
            self.assertEqual(status, 201, response)
            status, duplicate = api.rest_request('POST', endpoint, body, token)
            self.assertEqual(status, 200, duplicate)
            self.assertTrue(duplicate['duplicate'])
            modified = dict(body, extra='different')
            status, conflict = api.rest_request('POST', endpoint, modified, token)
            self.assertEqual(status, 409, conflict)
            output = demo.invoke_setup(['VerifyOperationalRequest("' + body['requestId'] + '","' + kind + '")'])
            self.assertIn('TDA_REQUEST_VERIFIED', output)


if __name__ == '__main__':
    unittest.main(verbosity=2)
