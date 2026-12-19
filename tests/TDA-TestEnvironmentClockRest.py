"""Reject future indoor readings without affecting the shared warehouse."""
from datetime import datetime, timedelta
import importlib.util
import os
from pathlib import Path
import unittest
import uuid

spec = importlib.util.spec_from_file_location('fixture', Path(__file__).with_name('TDA-TestEnvironmentRest.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class EnvironmentClockTests(unittest.TestCase):
    def test_future_and_pre_start_readings_do_not_change_stock(self):
        status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-ENV-CLOCK-' + uuid.uuid4().hex, 'durationSeconds': 600, 'hourSeconds': 60}, token)
        self.assertEqual(status, 201, run)
        start = datetime.fromisoformat(run['simulatedStart'])
        for observed in (start - timedelta(days=1), start + timedelta(days=1)):
            reading_id = 'TDA-INVALID-' + uuid.uuid4().hex
            body = {'readingId': reading_id, 'runId': run['runId'], 'areaId': 'A', 'observedAt': observed.strftime('%Y-%m-%d %H:%M:%S'), 'temperature': 20, 'humidity': 50, 'source': 'TEST'}
            status, result = fixture.api.rest_request('POST', '/environment-readings', body, token)
            self.assertEqual(status, 409, result)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAEnvironmentReading WHERE ID='" + reading_id + "'"), 0)


if __name__ == '__main__':
    unittest.main()
