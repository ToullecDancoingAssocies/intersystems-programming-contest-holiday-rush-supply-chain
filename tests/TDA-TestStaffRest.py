"""Exercise employee rosters and overtime instructions on a real IRIS game."""
from datetime import datetime, timedelta
import importlib.util
import os
from pathlib import Path
import time
import unittest
import uuid

spec = importlib.util.spec_from_file_location('fixture', Path(__file__).with_name('TDA-TestEnvironmentRest.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class StaffRestTests(unittest.TestCase):
    def test_roster_and_individual_hours(self):
        status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-STAFF-' + uuid.uuid4().hex, 'durationSeconds': 20000, 'hourSeconds': 60}, token)
        self.assertEqual(status, 201, run)
        run_id = run['runId']
        status, roster = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/employees', token=token)
        self.assertEqual(status, 200, roster)
        self.assertEqual([x['team'] for x in roster['employees']], [1, 1, 2])
        priorities_path = '/game-runs/' + run_id + '/team-priorities'
        status, priorities = fixture.api.rest_request('GET', priorities_path, token=token)
        self.assertEqual(status, 200, priorities)
        self.assertEqual([item['priority'] for item in priorities['teams']], ['RECEPTION', 'RECEPTION'])
        # Set only this newly created fixture run to a weekday at 07:00 simulated
        # time. Derive the target using the server's simulated local time; the
        # real system clock is not changed.
        now = time.time()
        today = datetime.fromisoformat(run['simulatedStart']) + timedelta(seconds=now - run['startedEpoch'])
        monday = (today + timedelta(days=(7 - today.weekday()) % 7 or 7)).date()
        target = datetime(monday.year, monday.month, monday.day, 7)
        start = now - (target - today).total_seconds() / 59
        fixture.sql_batch(["UPDATE SC_Data.TDAGameRun SET StartedEpoch=" + format(start, '.3f') + " WHERE ID='" + run_id + "'"])
        status, priority = fixture.api.rest_request('PUT', priorities_path + '/2', {'priority': 'PREPARATION'}, token)
        self.assertEqual(status, 200, priority)
        self.assertEqual(fixture.api.rest_request('PUT', priorities_path + '/1', {'priority': 'INVALID'}, token)[0], 400)
        status, priorities = fixture.api.rest_request('GET', priorities_path, token=token)
        self.assertEqual(status, 200, priorities)
        self.assertEqual([item['priority'] for item in priorities['teams']], ['RECEPTION', 'PREPARATION'])
        self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDATeamPriority WHERE RunID='" + run_id + "' AND TeamCode=2 AND Priority='PREPARATION'"), 1)
        first, second, third = [x['id'] for x in roster['employees']]
        path = '/game-runs/' + run_id + '/employees/' + first + '/shifts/' + monday.isoformat()
        status, shift = fixture.api.rest_request('GET', path, token=token)
        self.assertEqual(status, 200, shift)
        self.assertEqual(float(shift['plannedHours']), 8)
        status, shift = fixture.api.rest_request('PUT', path, {'plannedHours': 9.5}, token)
        self.assertEqual(status, 200, shift)
        self.assertEqual(float(shift['plannedHours']), 9.5)
        self.assertEqual(fixture.api.rest_request('PUT', path, {'plannedHours': 9.25}, token)[0], 400)
        status, unchanged = fixture.api.rest_request('GET', path, token=token)
        self.assertEqual(status, 200, unchanged)
        self.assertEqual(float(unchanged['plannedHours']), 9.5)
        other = path.replace(first, second)
        self.assertEqual(float(fixture.api.rest_request('GET', other, token=token)[1]['plannedHours']), 8)
        third_path = path.replace(first, third)
        self.assertEqual(fixture.api.rest_request('PUT', third_path, {'plannedHours': 10}, token)[0], 200)
        self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAEmployeeShift WHERE RunID='" + run_id + "' AND PlannedHours IN (9.5,10)"), 2)
        weekend = monday + timedelta(days=5)
        self.assertEqual(fixture.api.rest_request('GET', path.replace(monday.isoformat(), weekend.isoformat()), token=token)[0], 400)


if __name__ == '__main__':
    unittest.main()
