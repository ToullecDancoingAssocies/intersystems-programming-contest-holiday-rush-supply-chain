"""Exercise attendance draws and actual prior overtime in isolated IRIS games."""
from datetime import datetime, timedelta
import importlib.util
import json
import os
from pathlib import Path
import time
import unittest
import uuid

spec = importlib.util.spec_from_file_location('fixture', Path(__file__).with_name('TDA-TestEnvironmentRest.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


def move_clock(run, target):
    now = time.time()
    server_now = datetime.fromisoformat(run['simulatedStart']) + timedelta(seconds=now - run['startedEpoch'])
    start = now - (target - server_now).total_seconds() / 59
    fixture.sql_batch(["UPDATE SC_Data.TDAGameRun SET StartedEpoch=" + format(start, '.3f') + " WHERE ID='" + run['runId'] + "'"])


class AttendanceRestTests(unittest.TestCase):
    def test_absence_is_persisted_and_overtime_uses_completed_present_shift(self):
        status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        runs = []
        employee_ids = []
        try:
            for baseline in ('1', '0'):
                status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-ATTEND-' + uuid.uuid4().hex, 'durationSeconds': 20000, 'hourSeconds': 60}, token)
                self.assertEqual(status, 201, run)
                runs.append(run)
                status, roster = fixture.api.rest_request('GET', '/game-runs/' + run['runId'] + '/employees', token=token)
                self.assertEqual(status, 200, roster)
                ids = [row['id'] for row in roster['employees']]
                employee_ids.extend(ids)
                status, config = fixture.api.rest_request('GET', '/game-runs/' + run['runId'] + '/settings', token=token)
                self.assertEqual(status, 200, config)
                config['configuration']['settings']['ABSENCE_BASE_PROBABILITY']['value'] = baseline
                config['configuration']['settings']['ABSENCE_INCREASE_PER_OVERTIME_HOUR']['value'] = '0'
                snapshot = json.dumps(config['configuration'], separators=(',', ':')).replace("'", "''")
                fixture.sql_batch(["UPDATE SC_Data.TDAGameRun SET SettingsSnapshot='" + snapshot + "' WHERE ID='" + run['runId'] + "'"])
                server_start = datetime.fromisoformat(run['simulatedStart'])
                monday = (server_start + timedelta(days=(7 - server_start.weekday()) % 7 or 7)).date()
                # Populate earlier fixture shifts when the test is run on a weekday.
                # These are uniquely scoped test rows, not inferred production history.
                seed = []
                day = server_start.date() - timedelta(days=1)
                while day < monday:
                    if day.weekday() < 5:
                        for employee_id in ids[:2]:
                            uid = uuid.uuid4().hex
                            stamp = day.isoformat() + ' 06:00:00'
                            seed.append("INSERT INTO SC_Data.TDAAttendance (ID,RunID,EmployeeID,WorkDate,Status,OvertimeHistory,StartedAt,DecidedAt) VALUES ('" + uid + "','" + run['runId'] + "','" + employee_id + "',CAST('" + day.isoformat() + "' AS DATE),'PRESENT',0,CAST('" + stamp + "' AS TIMESTAMP),CAST('" + stamp + "' AS TIMESTAMP))")
                    day += timedelta(days=1)
                if seed:
                    fixture.sql_batch(seed)
                move_clock(run, datetime.combine(monday, datetime.min.time()).replace(hour=7))
                if baseline == '0':
                    shift = '/game-runs/' + run['runId'] + '/employees/' + ids[0] + '/shifts/' + monday.isoformat()
                    self.assertEqual(fixture.api.rest_request('PUT', shift, {'plannedHours': 10}, token)[0], 200)
                attendance = '/game-runs/' + run['runId'] + '/attendance/' + monday.isoformat() + '/1'
                status, result = fixture.api.rest_request('POST', attendance, {}, token)
                self.assertEqual(status, 200, result)
                self.assertEqual([x['status'] for x in result['employees']], ['ABSENT', 'ABSENT'] if baseline == '1' else ['PRESENT', 'PRESENT'])
                status, repeated = fixture.api.rest_request('POST', attendance, {}, token)
                self.assertEqual(status, 200, repeated)
                self.assertTrue(all(x['duplicate'] for x in repeated['employees']))
                self.assertEqual([x['absentUntil'] for x in repeated['employees']], [x['absentUntil'] for x in result['employees']])
                self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAAttendance WHERE RunID='" + run['runId'] + "' AND WorkDate=CAST('" + monday.isoformat() + "' AS DATE)"), 2)
                tuesday = monday + timedelta(days=1)
                move_clock(run, datetime.combine(tuesday, datetime.min.time()).replace(hour=7))
                status, previous = fixture.api.rest_request('POST', attendance, {}, token)
                self.assertEqual(status, 200, previous)
                self.assertTrue(all(x['duplicate'] for x in previous['employees']))
                status, next_day = fixture.api.rest_request('POST', '/game-runs/' + run['runId'] + '/attendance/' + tuesday.isoformat() + '/1', {}, token)
                self.assertEqual(status, 200, next_day)
                if baseline == '1':
                    for item in result['employees']:
                        if datetime.fromisoformat(item['absentUntil']).date() >= tuesday:
                            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAAttendance WHERE EmployeeID='" + item['employeeId'] + "' AND WorkDate=CAST('" + tuesday.isoformat() + "' AS DATE) AND Draw IS NULL"), 1)
                if baseline == '0':
                    status, observed = fixture.api.rest_request('GET', '/game-runs/' + run['runId'] + '/attendance/' + tuesday.isoformat(), token=token)
                    self.assertEqual(status, 200, observed)
                    values = {row['employeeId']: float(row['overtimeHistoryHours']) for row in observed['employees']}
                    self.assertEqual(values[ids[0]], 2)
                    self.assertEqual(values[ids[1]], 0)
        finally:
            if employee_ids:
                # Retain, but mark only alerts created for uniquely named fixture employees communicated.
                fixture.sql_batch(["UPDATE SC_Data.TDAAlert SET CommunicatedAt=CURRENT_TIMESTAMP WHERE AlertType='STAFF_ABSENCE' AND Message LIKE '%" + employee_id + "%' AND CommunicatedAt IS NULL" for employee_id in employee_ids])


if __name__ == '__main__':
    unittest.main()
