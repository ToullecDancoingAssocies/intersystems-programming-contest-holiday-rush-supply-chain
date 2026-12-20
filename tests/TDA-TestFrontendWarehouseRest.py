"""Exercise Sam's team priority and employee hours from a real browser."""
from datetime import datetime, timedelta
import importlib.util
import os
from pathlib import Path
import subprocess
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('fixture', ROOT / 'tests' / 'TDA-TestEnvironmentRest.py')
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)
spec = importlib.util.spec_from_file_location('attendance_test', ROOT / 'tests' / 'TDA-TestAttendanceRest.py')
attendance = importlib.util.module_from_spec(spec)
spec.loader.exec_module(attendance)


class FrontendWarehouseTests(unittest.TestCase):
    def test_sam_changes_hours_and_priority(self):
        status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-UIWORK-' + uuid.uuid4().hex, 'durationSeconds': 40000, 'hourSeconds': 60}, token)
        self.assertEqual(status, 201, run)
        status, roster = fixture.api.rest_request('GET', '/game-runs/' + run['runId'] + '/employees', token=token)
        self.assertEqual(status, 200, roster)
        employee = roster['employees'][0]['id']
        origin = datetime.fromisoformat(run['simulatedStart'])
        monday = (origin + timedelta(days=(7-origin.weekday()) % 7 or 7)).date()
        attendance.move_clock(run, datetime.combine(monday, datetime.min.time()).replace(hour=10))
        env = dict(os.environ, TDA_UI_RUN_ID=run['runId'], TDA_UI_EMPLOYEE=employee, TDA_UI_WORKDATE=monday.isoformat())
        result = subprocess.run(['node', str(ROOT / 'tests' / 'TDA-TestFrontend.cjs')], env=env, text=True, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAEmployeeShift WHERE EmployeeID='" + employee + "' AND PlannedHours=9"), 1)
        self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDATeamPriority WHERE RunID='" + run['runId'] + "' AND TeamCode=1 AND Priority='PREPARATION'"), 1)


if __name__ == '__main__':
    unittest.main()
