"""An arrived carrier without staff costs a visit but collects no packages."""
from datetime import datetime, timedelta
import importlib.util
import json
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


class EmptyCarrierVisitTests(unittest.TestCase):
    def test_absent_staff_means_empty_charged_visit(self):
        status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-EMPTY-' + uuid.uuid4().hex, 'durationSeconds': 20000, 'hourSeconds': 60}, token)
        self.assertEqual(status, 201, run)
        run_id = run['runId']
        status, roster = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/employees', token=token)
        self.assertEqual(status, 200, roster)
        origin = datetime.fromisoformat(run['simulatedStart'])
        monday = (origin + timedelta(days=(7-origin.weekday()) % 7 or 7)).date()
        visit_at = datetime.combine(monday, datetime.min.time()).replace(hour=10)
        attendance_test.move_clock(run, visit_at + timedelta(hours=1))
        clock = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-work-clock:' + run_id).hex
        event_id = uuid.uuid4().hex
        payload = json.dumps({'actualArrival': visit_at.strftime('%Y-%m-%d %H:%M:%S'), 'capacityKg': '100', 'visitCost': '50', 'costIncurred': '50', 'currency': 'USD', 'carrierId': 'CAR001', 'visitType': 'STANDARD', 'handoverProcessed': False}, separators=(',', ':'))
        statements = ["UPDATE SC_Data.TDASimulationEvent SET ScheduledAt=CAST('" + visit_at.strftime('%Y-%m-%d %H:%M:%S') + "' AS TIMESTAMP) WHERE ID='" + clock + "'",
                      "INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES ('" + event_id + "','" + run_id + "','CARRIER_VISIT',CAST('" + visit_at.strftime('%Y-%m-%d %H:%M:%S') + "' AS TIMESTAMP),'ARRIVED','" + payload + "')"]
        for employee in roster['employees']:
            if employee['team'] == 1:
                at = monday.isoformat() + ' 06:00:00'
                statements.append("INSERT INTO SC_Data.TDAAttendance (ID,RunID,EmployeeID,WorkDate,Status,OvertimeHistory,StartedAt,DecidedAt) VALUES ('" + uuid.uuid4().hex + "','" + run_id + "','" + employee['id'] + "',CAST('" + monday.isoformat() + "' AS DATE),'ABSENT',0,CAST('" + at + "' AS TIMESTAMP),CAST('" + at + "' AS TIMESTAMP))")
        fixture.sql_batch(statements)
        path = '/game-runs/' + run_id + '/carrier-requests/process-handovers'
        try:
            status, result = fixture.api.rest_request('POST', path, {}, token)
            self.assertEqual(status, 200, result)
            self.assertEqual((result['processed'], result['staffPresent'], result['collectedPackages']), (1, False, []))
            self.assertEqual(fixture.api.rest_request('POST', path, {}, token)[1]['processed'], 0)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDASimulationEvent WHERE ID='" + event_id + "' AND Payload LIKE '%\"costIncurred\":\"50\"%' AND Payload LIKE '%\"handoverProcessed\":true%'"), 1)
        finally:
            fixture.sql_batch(["UPDATE SC_Data.TDASimulationEvent SET Status='CANCELLED' WHERE ID='" + event_id + "'"])


if __name__ == '__main__':
    unittest.main()
