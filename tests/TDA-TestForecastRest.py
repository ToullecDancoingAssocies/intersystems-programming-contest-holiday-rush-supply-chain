"""Exercise forecast creation and retrieval against the real IRIS database."""
import importlib.util
import os
from pathlib import Path
import subprocess
import unittest

spec = importlib.util.spec_from_file_location('csv_rest', Path(__file__).with_name('TDA-TestCsvImportation.py'))
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)


class ForecastTests(unittest.TestCase):
    def test_create_and_read_forecast(self):
        status, login = api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        body = {'notes': 'Integration test', 'lines': [{'productId': 'PART-FIR', 'quantity': 12, 'unit': 'EACH', 'neededBy': '2027-01-15'}]}
        status, created = api.rest_request('POST', '/forecasts', body, token)
        self.assertEqual(status, 201, created)
        status, listing = api.rest_request('GET', '/forecasts', token=token)
        self.assertEqual(status, 200, listing)
        self.assertIn(created['forecastId'], [item['forecastId'] for item in listing['forecasts']])
        status, result = api.rest_request('GET', '/forecasts/' + created['forecastId'], token=token)
        self.assertEqual(status, 200, result)
        self.assertEqual(result['notes'], 'Integration test')
        self.assertEqual(result['lines'][0]['productId'], 'PART-FIR')
        self.assertEqual(float(result['lines'][0]['quantity']), 12)
        self.assertEqual(result['lines'][0]['neededBy'][:10], '2027-01-15')
        forecast_id = created['forecastId']
        self.assertRegex(forecast_id, r'^[0-9a-f]{32}$')
        sql = ("SELECT COUNT(*) AS n FROM SC_Data.TDAForecastDecision f JOIN SC_Data.TDAForecastLine l "
               "ON l.ForecastID=f.ID WHERE f.ID='" + forecast_id + "' AND l.ProductID='PART-FIR' AND l.Quantity=12")
        command = 'SET r=##class(%SQL.Statement).%ExecDirect(,"' + sql + '") IF r.%Next() { WRITE "VERIFIED=",r.%Get("n"),! } ELSE { WRITE "SQL_ERROR=",r.%Message,! }'
        check = subprocess.run(['docker', 'exec', '-i', os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur'),
                                'iris', 'session', os.environ.get('TDA_IRIS_INSTANCE', 'IRIS'),
                                '-U', os.environ.get('TDA_IRIS_NAMESPACE', 'SC')],
                               input=command + '\nHALT\n', text=True, capture_output=True, timeout=60)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        self.assertIn('VERIFIED=1', check.stdout)
        invalid = {'lines': [{'productId': 'UNKNOWN', 'quantity': 1, 'unit': 'EACH', 'neededBy': '2027-01-15'}]}
        status, result = api.rest_request('POST', '/forecasts', invalid, token)
        self.assertEqual(status, 400, result)


if __name__ == '__main__':
    unittest.main(verbosity=2)
