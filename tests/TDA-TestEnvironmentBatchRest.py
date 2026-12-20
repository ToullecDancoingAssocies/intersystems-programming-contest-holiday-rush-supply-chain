"""Exercise atomic paired sensor reads only on the dedicated isolated instance."""
import importlib.util
import os
from pathlib import Path
import unittest
import uuid

spec = importlib.util.spec_from_file_location('fixture', Path(__file__).with_name('TDA-TestEnvironmentRest.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class EnvironmentBatchTests(unittest.TestCase):
    def test_batch_is_atomic_and_idempotent(self):
        if os.environ.get('TDA_IRIS_CONTAINER') != 'tda-isolated-scenario-sco-1' or os.environ.get('TDA_TEST_BASE_URL') not in ('http://localhost:54881/api/compass/v1', 'http://127.0.0.1:54881/api/compass/v1'):
            self.skipTest('Area-wide readings require the dedicated isolated instance')
        status, login = fixture.api.rest_request('POST','/login',{'user':os.environ.get('TDA_TEST_USER','TDA'),'password':os.environ.get('TDA_TEST_PASSWORD','TDA')})
        self.assertEqual(status,200,login)
        token = login['access_token']
        status, run = fixture.api.rest_request('POST','/game-runs',{'gameId':'TDA-BATCH-'+uuid.uuid4().hex,'durationSeconds':600,'hourSeconds':60},token)
        self.assertEqual(status,201,run)
        stamp = run['simulatedStart']
        def entry(area):
            return {'readingId':'TDA-BATCH-'+uuid.uuid4().hex,'areaId':area,'observedAt':stamp,'temperature':20,'humidity':50,'source':'TEST'}
        a,b = entry('A'),entry('B')
        body = {'runId':run['runId'],'readings':[a,b]}
        status, result = fixture.api.rest_request('POST','/environment-readings/batch',body,token)
        self.assertEqual(status,200,result)
        self.assertEqual([x['newBlocks'] for x in result['readings']],[0,0])
        status, repeated = fixture.api.rest_request('POST','/environment-readings/batch',body,token)
        self.assertEqual(status,200,repeated)
        self.assertTrue(all(x['duplicate'] for x in repeated['readings']))
        new, invalid = entry('A'),entry('C')
        status, result = fixture.api.rest_request('POST','/environment-readings/batch',{'runId':run['runId'],'readings':[new,invalid]},token)
        self.assertEqual(status,400,result)
        self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAEnvironmentReading WHERE ID='" + new['readingId'] + "'"),0)


if __name__ == '__main__':
    unittest.main()
