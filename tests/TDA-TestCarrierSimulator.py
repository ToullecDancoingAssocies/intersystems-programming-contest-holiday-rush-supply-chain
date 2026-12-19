"""Exercise the separate SIM carrier over the Docker network."""
import json
import os
import subprocess
import unittest
import uuid


class CarrierSimulatorTests(unittest.TestCase):
    def test_schedule_cutoff_weekend_and_idempotence(self):
        suffix = uuid.uuid4().hex
        script = r'''
import json,sys
from urllib.request import Request,urlopen
from urllib.error import HTTPError
suffix=sys.argv[1]
base='http://sim-carrier:8091/SIM/pickup-requests'
def send(payload):
    req=Request(base, data=json.dumps(payload).encode(), headers={'Content-Type':'application/json'}, method='POST')
    try:
        with urlopen(req, timeout=10) as response:
            return response.status,json.load(response)
    except HTTPError as exc:
        return exc.code,json.loads(exc.read())
common={'runId':'test-'+suffix,'carrierId':'TEST','trigger':'AUTOMATIC','visitType':'STANDARD'}
friday=dict(common,requestId='friday-'+suffix,requestedAt='2026-12-18 16:30:00',delaysSeconds=[10800,3600])
weekend=dict(common,requestId='weekend-'+suffix,requestedAt='2026-12-19 10:00:00',delaysSeconds=[3600],visitType='OVERSIZED')
late=dict(common,requestId='manual-'+suffix,requestedAt='2026-12-18 16:30:01',delaysSeconds=[3600],trigger='MANUAL')
print('TDA_SIM_RESULTS='+json.dumps([send(friday),send(friday),send(dict(friday,visitType='OVERSIZED')),send(weekend),send(late)]))
'''
        result = subprocess.run(['docker', 'exec', '-i', os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur'),
                                 '/usr/bin/python3', '-', suffix], input=script, text=True, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('TDA_SIM_RESULTS=', result.stdout, result.stdout)
        results = json.loads(result.stdout.split('TDA_SIM_RESULTS=', 1)[1].splitlines()[0])
        self.assertEqual([item[0] for item in results], [201, 200, 409, 201, 400])
        self.assertEqual(results[0][1]['arrivalAt'], '2026-12-21 10:00:00')
        self.assertEqual(results[0][1]['missedDates'], ['2026-12-18'])
        self.assertTrue(results[1][1]['duplicate'])
        self.assertEqual(results[3][1]['arrivalAt'], '2026-12-21 10:00:00')


if __name__ == '__main__':
    unittest.main()
