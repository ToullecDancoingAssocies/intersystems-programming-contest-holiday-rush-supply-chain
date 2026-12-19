"""Environmental repair work outranks newly available receiving work."""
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


class EnvironmentRepairPriorityTests(unittest.TestCase):
    def test_environment_repair_goes_first(self):
        status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-ENV-PRIORITY-' + uuid.uuid4().hex, 'durationSeconds': 20000, 'hourSeconds': 60}, token)
        self.assertEqual(status, 201, run)
        run_id = run['runId']
        status, config = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/settings', token=token)
        self.assertEqual(status, 200, config)
        config['configuration']['settings']['PRODUCTIVITY_KG_PER_HOUR']['value'] = '10'
        snapshot = json.dumps(config['configuration'], separators=(',', ':')).replace("'", "''")
        status, roster = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/employees', token=token)
        self.assertEqual(status, 200, roster)
        origin = datetime.fromisoformat(run['simulatedStart'])
        monday = (origin + timedelta(days=(7-origin.weekday()) % 7 or 7)).date()
        at = datetime.combine(monday, datetime.min.time()).replace(hour=7)
        stamp = at.strftime('%Y-%m-%d %H:%M:%S')
        clock = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-work-clock:' + run_id).hex
        receive_event, repair_event, receive_task, repair_task = (uuid.uuid4().hex for _ in range(4))
        statements = ["UPDATE SC_Data.TDAGameRun SET SettingsSnapshot='" + snapshot + "' WHERE ID='" + run_id + "'", "UPDATE SC_Data.TDASimulationEvent SET ScheduledAt=CAST('" + stamp + "' AS TIMESTAMP) WHERE ID='" + clock + "'"]
        for employee in roster['employees']:
            if employee['team'] == 1:
                start = monday.isoformat() + ' 06:00:00'
                statements.append("INSERT INTO SC_Data.TDAAttendance (ID,RunID,EmployeeID,WorkDate,Status,OvertimeHistory,StartedAt,DecidedAt) VALUES ('" + uuid.uuid4().hex + "','" + run_id + "','" + employee['id'] + "',CAST('" + monday.isoformat() + "' AS DATE),'PRESENT',0,CAST('" + start + "' AS TIMESTAMP),CAST('" + start + "' AS TIMESTAMP))")
        for event, kind in ((receive_event, 'RECEIVING_WAIT'), (repair_event, 'ENVIRONMENT_INSPECTION')):
            statements.append("INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES ('" + event + "','" + run_id + "','" + kind + "',CAST('" + stamp + "' AS TIMESTAMP),'PENDING','{}')")
        for task, kind, event in ((receive_task, 'RECEIVING', receive_event), (repair_task, 'ENV_REPAIR', repair_event)):
            statements.append("INSERT INTO SC_Data.TDAWarehouseTask (ID,RunID,RequestID,TaskType,SourceID,WeightKg,CompletedKg,ProgressFine,Status,CreatedAt) VALUES ('" + task + "','" + run_id + "','" + task + "','" + kind + "','" + event + "',10,0,0,'WAITING',CAST('" + stamp + "' AS TIMESTAMP))")
        fixture.sql_batch(statements)
        try:
            attendance_test.move_clock(run, at + timedelta(minutes=31))
            status, result = fixture.api.rest_request('POST', '/game-runs/' + run_id + '/warehouse-tasks/tick', {}, token)
            self.assertEqual(status, 200, result)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAWarehouseTask WHERE ID='" + repair_task + "' AND Status='WORK_DONE'"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAWarehouseTask WHERE ID='" + receive_task + "' AND CompletedKg<1"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDATaskWork WHERE TaskID='" + repair_task + "' AND CompletedKg>0"), 2)
        finally:
            fixture.sql_batch(["UPDATE SC_Data.TDAWarehouseTask SET Status='CANCELLED' WHERE RunID='" + run_id + "'", "UPDATE SC_Data.TDASimulationEvent SET Status='CANCELLED' WHERE ID IN ('" + receive_event + "','" + repair_event + "')"])


if __name__ == '__main__':
    unittest.main()
