"""Exercise the separate SIM supplier over the Docker network."""
import json
import os
import subprocess
import unittest
import uuid


class SupplierSimulatorTests(unittest.TestCase):
    def test_early_on_time_late_and_idempotence(self):
        suffix = uuid.uuid4().hex
        script = r'''
import json,sys
from urllib.request import Request,urlopen
from urllib.error import HTTPError
suffix=sys.argv[1]
base='http://sim-supplier:8090/SIM/supplier-orders'
def send(payload):
    req=Request(base, data=json.dumps(payload).encode(), headers={'Content-Type':'application/json'}, method='POST')
    try:
        with urlopen(req, timeout=10) as response:
            return response.status,json.load(response)
    except HTTPError as exc:
        return exc.code,json.loads(exc.read())
common={'runId':'test-'+suffix,'supplierId':'TEST','productId':'TEST','unit':'EACH','quantity':3,
        'orderedAt':'2027-01-01 09:00:00','leadTime':4,'leadTimeUnit':'Days'}
results=[]
for name,offset in [('early',-24),('ontime',0),('late',24)]:
    payload=dict(common,requestId=name+'-'+suffix,offsetHours=offset)
    results.append(send(payload))
    if name=='early':
        results.append(send(payload))
        results.append(send(dict(payload,quantity=4)))
print('TDA_SIM_RESULTS='+json.dumps(results))
'''
        result = subprocess.run(['docker', 'exec', '-i', os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur'),
                                 '/usr/bin/python3', '-', suffix], input=script, text=True, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('TDA_SIM_RESULTS=', result.stdout, result.stdout)
        results = json.loads(result.stdout.split('TDA_SIM_RESULTS=', 1)[1].splitlines()[0])
        self.assertEqual([item[0] for item in results], [201, 200, 409, 201, 201])
        self.assertEqual([results[index][1]['arrivalAt'] for index in (0, 3, 4)],
                         ['2027-01-04 09:00:00', '2027-01-05 09:00:00', '2027-01-06 09:00:00'])
        self.assertTrue(results[1][1]['duplicate'])


if __name__ == '__main__':
    unittest.main()
