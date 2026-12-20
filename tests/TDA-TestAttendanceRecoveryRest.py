"""Recover missed shifts only when doing so cannot rewrite advanced work."""
from datetime import datetime, timedelta
import importlib.util
import os
from pathlib import Path
import unittest
import uuid

base = Path(__file__).parent
spec = importlib.util.spec_from_file_location('fixture', base / 'TDA-TestEnvironmentRest.py')
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)
spec = importlib.util.spec_from_file_location('attendance_test', base / 'TDA-TestAttendanceRest.py')
attendance = importlib.util.module_from_spec(spec)
spec.loader.exec_module(attendance)


class AttendanceRecoveryTests(unittest.TestCase):
    def test_recovery_and_advanced_work_guard(self):
        status, login = fixture.api.rest_request('POST', '/login', {'user':os.environ.get('TDA_TEST_USER','TDA'),'password':os.environ.get('TDA_TEST_PASSWORD','TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        for conflict in (False, True):
            suffix = uuid.uuid4().hex
            status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId':'TDA-RECOVER-' + suffix,'durationSeconds':40000,'hourSeconds':60}, token)
            self.assertEqual(status, 201, run)
            origin = datetime.fromisoformat(run['simulatedStart'])
            monday = (origin + timedelta(days=(7-origin.weekday()) % 7 or 7)).date()
            attendance.move_clock(run, datetime.combine(monday, datetime.min.time()).replace(hour=23))
            if conflict:
                clock = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-work-clock:' + run['runId']).hex
                at = monday.isoformat() + ' 10:00:00'
                fixture.sql_batch([
                    "UPDATE SC_Data.TDASimulationEvent SET ScheduledAt=CAST('" + at + "' AS TIMESTAMP) WHERE ID='" + clock + "'",
                    "INSERT INTO SC_Data.TDAWarehouseTask (ID,RunID,RequestID,TaskType,SourceID,WeightKg,CompletedKg,Status,CreatedAt) VALUES ('" + suffix + "','" + run['runId'] + "','request-" + suffix + "','RECEPTION','fixture',1,0,'WAITING',CAST('" + monday.isoformat() + " 07:00:00' AS TIMESTAMP))",
                ])
            path = '/game-runs/' + run['runId'] + '/attendance/' + monday.isoformat() + '/1'
            status, result = fixture.api.rest_request('POST', path, {}, token)
            if conflict:
                self.assertEqual(status, 409, result)
                self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAAttendance WHERE RunID='" + run['runId'] + "'"), 0)
                fixture.sql_batch(["UPDATE SC_Data.TDAWarehouseTask SET Status='CANCELLED' WHERE RunID='" + run['runId'] + "'"])
            else:
                self.assertEqual(status, 200, result)
                self.assertTrue(result['recovered'])
                self.assertEqual(len(result['employees']), 2)
                self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAAttendance WHERE RunID='" + run['runId'] + "' AND DecidedAt>CAST('" + monday.isoformat() + " 14:00:00' AS TIMESTAMP)"), 2)
                self.assertEqual(fixture.api.rest_request('POST', path, {}, token)[0], 200)


if __name__ == '__main__':
    unittest.main()
