"""Tests REST d'import distincts pour chaque CSV."""
import json
import os
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]

# Liste explicite : l'ajout ou la suppression d'un CSV oblige a revoir les tests.
CSV_FILES = (
    'humidityPolicies.csv', 'carriers.csv', 'suppliers.csv',
    'componentSubstitutions.csv', 'customers.csv', 'inventoryLosses.csv',
    'humidityReadings.csv', 'stockReservations.csv', 'BOM.csv', 'locations.csv',
    'inventoryThresholds.csv', 'products.csv', 'preparationCapacity.csv',
    'productSupplier.csv', 'demandPlan.csv', 'productInventory.csv',
    'shippingCosts.csv', 'purchaseOrders.csv', 'purchaseOrderLines.csv',
    'supplyShipments.csv', 'salesOrders.csv', 'supplyShipmentLines.csv',
    'salesShipments.csv', 'salesOrderLines.csv', 'salesShipmentLines.csv',
)


def rest_request(method, path, body=None, token=None):
    base = os.environ.get('TDA_TEST_BASE_URL', 'http://localhost:54774/api/compass/v1').rstrip('/')
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode('utf-8')
    try:
        response = urlopen(Request(base + path, data=data, headers=headers, method=method), timeout=300)
    except HTTPError as exc:
        response = exc
    with response:
        raw = response.read().decode('utf-8', errors='replace')
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = raw
        return response.status, payload


class CsvRestImportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        status, response = rest_request('POST', '/login', {
            'user': os.environ.get('TDA_TEST_USER', 'TDA'),
            'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA'),
        })
        if status != 200 or not isinstance(response, dict) or not response.get('access_token'):
            raise RuntimeError('Connexion JWT impossible (HTTP {})'.format(status))
        cls.token = response['access_token']
        status, identity = rest_request('GET', '/auth-check', token=cls.token)
        if status != 200 or not isinstance(identity, dict) or identity.get('namespace') != 'SC':
            raise RuntimeError('Verification du namespace SC impossible (HTTP {})'.format(status))


def make_rest_import_test(filename):
    def test_import(self):
        content = (ROOT / 'data' / filename).read_text(encoding='utf-8-sig')
        status, response = rest_request('POST', '/importation', {
            'filename': filename, 'csv': content,
        }, token=self.token)
        self.assertEqual(status, 200, '{} : HTTP {} : {}'.format(filename, status, response))
        if not isinstance(response, dict):
            self.fail('La reponse REST doit etre un objet JSON')
            return
        self.assertEqual(response.get('filename'), filename)
        self.assertEqual(response.get('status'), 'imported')
        self.assertTrue(response.get('import_id'))
    return test_import


for index, filename in enumerate(CSV_FILES, start=1):
    test = make_rest_import_test(filename)
    name = 'test_{:02d}_{}'.format(index, filename.replace('.csv', ''))
    test.__name__ = name
    setattr(CsvRestImportTests, name, test)


if __name__ == '__main__':
    unittest.main(verbosity=2)
