"""Verify accrued payroll using isolated game attendance in real IRIS."""
from datetime import datetime, timedelta
from decimal import Decimal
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
attendance_test = importlib.util.module_from_spec(spec)
spec.loader.exec_module(attendance_test)


class PayrollTests(unittest.TestCase):
    def test_present_absent_overtime_and_missing_attendance(self):
        status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-PAYROLL-' + uuid.uuid4().hex, 'durationSeconds': 20000, 'hourSeconds': 60}, token)
        self.assertEqual(status, 201, run)
        run_id = run['runId']
        status, roster = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/employees', token=token)
        self.assertEqual(status, 200, roster)
        employees = roster['employees']
        origin = datetime.fromisoformat(run['simulatedStart'])
        monday = (origin + timedelta(days=(7-origin.weekday()) % 7 or 7)).date()
        attendance_test.move_clock(run, datetime.combine(monday, datetime.min.time()).replace(hour=16, minute=30))
        path = '/game-runs/' + run_id + '/payroll'
        self.assertEqual(fixture.api.rest_request('GET', path, token=token)[0], 409)
        statements = []
        day = origin.date() - timedelta(days=2)
        while day <= monday:
            if day.weekday() < 5:
                for index, employee in enumerate(employees):
                    state = 'ABSENT' if day == monday and index == 1 else 'PRESENT'
                    at = day.isoformat() + (' 06:00:00' if employee['team'] == 1 else ' 14:00:00')
                    statements.append("INSERT INTO SC_Data.TDAAttendance (ID,RunID,EmployeeID,WorkDate,Status,OvertimeHistory,StartedAt,DecidedAt) VALUES ('" + uuid.uuid4().hex + "','" + run_id + "','" + employee['id'] + "',CAST('" + day.isoformat() + "' AS DATE),'" + state + "',0,CAST('" + at + "' AS TIMESTAMP),CAST('" + at + "' AS TIMESTAMP))")
            day += timedelta(days=1)
        statements.append("INSERT INTO SC_Data.TDAEmployeeShift (ID,RunID,EmployeeID,WorkDate,PlannedHours,InstructedAt) VALUES ('" + uuid.uuid4().hex + "','" + run_id + "','" + employees[0]['id'] + "',CAST('" + monday.isoformat() + "' AS DATE),10,CAST('" + monday.isoformat() + " 10:00:00' AS TIMESTAMP))")
        fixture.sql_batch(statements)
        status, payroll = fixture.api.rest_request('GET', path, token=token)
        self.assertEqual(status, 200, payroll)
        self.assertFalse(payroll['accountingPosted'])
        for index, expected in ((0, ('8.000000', '2.000000')), (1, ('8.000000', '0.000000'))):
            day = next(item for item in payroll['employees'][index]['days'] if item['workDate'] == monday.isoformat())
            self.assertEqual((day['regularHours'], day['overtimeHours']), expected)
            self.assertEqual(day['accruedPay'], '84.00' if index == 0 else '64.00')
        day = next(item for item in payroll['employees'][2]['days'] if item['workDate'] == monday.isoformat())
        self.assertGreaterEqual(Decimal(day['regularHours']), Decimal('2.5'))
        self.assertLess(Decimal(day['regularHours']), Decimal('2.6'))
        self.assertEqual(day['overtimeHours'], '0.000000')
        self.assertEqual(sum(Decimal(item['accruedPay']) for item in payroll['employees']), Decimal(payroll['accruedPayroll']))


if __name__ == '__main__':
    unittest.main()
