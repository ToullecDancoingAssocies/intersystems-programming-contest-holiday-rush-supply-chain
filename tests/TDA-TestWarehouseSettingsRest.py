"""Exercise the real REST endpoint and verify values directly in IRIS.

TDA_TEST_BASE_URL identifies the deployed API. The test temporarily changes the
pickup cost and restores it afterwards; do not run concurrently with edits.
"""
import json
import os
import subprocess
import unittest
from decimal import Decimal
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE = os.environ.get('TDA_TEST_BASE_URL', 'http://localhost:54774/api/compass/v1').rstrip('/')


def request(method, path, body=None, token=None):
    headers = {'Accept': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    data = None
    if body is not None:
        headers['Content-Type'] = 'application/json'
        data = json.dumps(body).encode()
    try:
        with urlopen(Request(BASE + path, data=data, headers=headers, method=method), timeout=15) as result:
            return result.status, json.load(result)
    except HTTPError as exc:
        with exc:
            return exc.code, json.loads(exc.read())


class SettingsRestTests(unittest.TestCase):
    def test_settings_real_rest_and_sql(self):
        status, login = request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200)
        token = login['access_token']
        status, result = request('GET', '/warehouse-settings', token=token)
        self.assertEqual(status, 200)
        settings = {item['key']: item for item in result['settings']}
        self.assertIn('PICKUP_COST', settings)
        value = settings['PICKUP_COST']['value']
        temporary = Decimal(value) + Decimal('0.01')
        try:
            self.assertEqual(request('PUT', '/warehouse-settings/PICKUP_COST', {'value': str(temporary)}, token)[0], 200)
            status, updated = request('GET', '/warehouse-settings', token=token)
            self.assertEqual(status, 200)
            current = {item['key']: item['value'] for item in updated['settings']}
            self.assertEqual(Decimal(current['PICKUP_COST']), temporary)
        finally:
            self.assertEqual(request('PUT', '/warehouse-settings/PICKUP_COST', {'value': value}, token)[0], 200)
        self.assertEqual(request('PUT', '/warehouse-settings/HUMIDITY_REPAIR_PROBABILITY', {'value': 2}, token)[0], 400)
        self.assertEqual(request('PUT', '/warehouse-settings/NO_SUCH_SETTING', {'value': 1}, token)[0], 404)
        commands = ['set r=##class(%SQL.Statement).%ExecDirect(,"SELECT SettingValue AS Cost FROM SC_Data.TDAWarehouseSetting WHERE SettingKey=\'PICKUP_COST\'")',
                    'if r.%Next() { write "TDA_PICKUP_COST=",r.Cost,! }', 'halt']
        proc = subprocess.run(['docker', 'exec', '-i', os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur'), 'iris', 'session', os.environ.get('TDA_IRIS_INSTANCE', 'IRIS'), '-U', 'SC'], input='\n'.join(commands)+'\n', text=True, capture_output=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn('TDA_PICKUP_COST=' + value, proc.stdout)


if __name__ == '__main__':
    unittest.main()
