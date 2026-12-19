"""Verify concurrent staff work and clock conservation in real IRIS."""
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


class WorkSchedulerTests(unittest.TestCase):
    def test_shift_end_pauses_until_next_team_attendance_is_recorded(self):
        status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        suffix = uuid.uuid4().hex
        status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-WORK-SHIFT-' + suffix, 'durationSeconds': 20000, 'hourSeconds': 60}, token)
        self.assertEqual(status, 201, run)
        run_id = run['runId']
        status, config = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/settings', token=token)
        self.assertEqual(status, 200, config)
        config['configuration']['settings']['ABSENCE_BASE_PROBABILITY']['value'] = '0'
        config['configuration']['settings']['ABSENCE_INCREASE_PER_OVERTIME_HOUR']['value'] = '0'
        config['configuration']['settings']['PRODUCTIVITY_KG_PER_HOUR']['value'] = '10'
        snapshot = json.dumps(config['configuration'], separators=(',', ':')).replace("'", "''")
        fixture.sql_batch(["UPDATE SC_Data.TDAGameRun SET SettingsSnapshot='" + snapshot + "' WHERE ID='" + run_id + "'"])
        origin = datetime.fromisoformat(run['simulatedStart'])
        monday = (origin + timedelta(days=(7 - origin.weekday()) % 7 or 7)).date()
        at_start = datetime.combine(monday, datetime.min.time()).replace(hour=13, minute=30)
        attendance_test.move_clock(run, at_start)
        status, roster = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/employees', token=token)
        self.assertEqual(status, 200, roster)
        seeds = []
        day = origin.date() - timedelta(days=1)
        while day < monday:
            if day.weekday() < 5:
                for employee in roster['employees']:
                    stamp = day.isoformat() + (' 06:00:00' if employee['team'] == 1 else ' 14:00:00')
                    seeds.append("INSERT INTO SC_Data.TDAAttendance (ID,RunID,EmployeeID,WorkDate,Status,OvertimeHistory,StartedAt,DecidedAt) VALUES ('" + uuid.uuid4().hex + "','" + run_id + "','" + employee['id'] + "',CAST('" + day.isoformat() + "' AS DATE),'PRESENT',0,CAST('" + stamp + "' AS TIMESTAMP),CAST('" + stamp + "' AS TIMESTAMP))")
            day += timedelta(days=1)
        if seeds:
            fixture.sql_batch(seeds)
        status, attendance = fixture.api.rest_request('POST', '/game-runs/' + run_id + '/attendance/' + monday.isoformat() + '/1', {}, token)
        self.assertEqual(status, 200, attendance)
        source = 'TDA-WORK-SHIFT-' + suffix
        path = '/game-runs/' + run_id + '/warehouse-tasks'
        try:
            stamp = at_start.strftime('%Y-%m-%d %H:%M:%S')
            fixture.sql_batch(["INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES ('" + source + "','" + run_id + "','ENVIRONMENT_INSPECTION',CAST('" + stamp + "' AS TIMESTAMP),'PENDING','{}')"])
            status, task = fixture.api.rest_request('POST', path, {'requestId': 'shift-' + suffix, 'type': 'ENV_INSPECTION', 'sourceId': source, 'weightKg': 20}, token)
            self.assertEqual(status, 201, task)
            clock = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-work-clock:' + run_id).hex
            fixture.sql_batch(["UPDATE SC_Data.TDAWarehouseTask SET CreatedAt=CAST('" + stamp + "' AS TIMESTAMP) WHERE ID='" + task['taskId'] + "'",
                               "UPDATE SC_Data.TDASimulationEvent SET ScheduledAt=CAST('" + stamp + "' AS TIMESTAMP) WHERE ID='" + clock + "'"])
            attendance_test.move_clock(run, at_start + timedelta(hours=1))
            status, result = fixture.api.rest_request('POST', path + '/tick', {}, token)
            self.assertEqual(status, 200, result)
            self.assertTrue(result['needsAttendance'])
            self.assertEqual(result['processedThrough'][:16], monday.isoformat() + ' 14:00')
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAWarehouseTask WHERE ID='" + task['taskId'] + "' AND ProgressFine=10"), 1)
            status, attendance = fixture.api.rest_request('POST', '/game-runs/' + run_id + '/attendance/' + monday.isoformat() + '/2', {}, token)
            self.assertEqual(status, 200, attendance)
            status, result = fixture.api.rest_request('POST', path + '/tick', {}, token)
            self.assertEqual(status, 200, result)
            self.assertFalse(result['needsAttendance'])
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAWarehouseTask WHERE ID='" + task['taskId'] + "' AND ProgressFine>=15 AND ProgressFine<20"), 1)
            attendance_test.move_clock(run, at_start + timedelta(hours=1, minutes=31))
            status, result = fixture.api.rest_request('POST', path + '/tick', {}, token)
            self.assertEqual(status, 200, result)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAWarehouseTask WHERE ID='" + task['taskId'] + "' AND Status='WORK_DONE' AND ProgressFine=20"), 1)
        finally:
            fixture.sql_batch(["UPDATE SC_Data.TDAWarehouseTask SET Status='CANCELLED' WHERE RunID='" + run_id + "'",
                               "UPDATE SC_Data.TDASimulationEvent SET Status='CANCELLED' WHERE ID='" + source + "'"])

    def test_absent_employees_do_not_advance_work(self):
        status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        suffix = uuid.uuid4().hex
        status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-WORK-ABSENT-' + suffix, 'durationSeconds': 20000, 'hourSeconds': 60}, token)
        self.assertEqual(status, 201, run)
        run_id = run['runId']
        status, config = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/settings', token=token)
        self.assertEqual(status, 200, config)
        config['configuration']['settings']['ABSENCE_BASE_PROBABILITY']['value'] = '1'
        config['configuration']['settings']['ABSENCE_INCREASE_PER_OVERTIME_HOUR']['value'] = '0'
        snapshot = json.dumps(config['configuration'], separators=(',', ':')).replace("'", "''")
        fixture.sql_batch(["UPDATE SC_Data.TDAGameRun SET SettingsSnapshot='" + snapshot + "' WHERE ID='" + run_id + "'"])
        origin = datetime.fromisoformat(run['simulatedStart'])
        monday = (origin + timedelta(days=(7 - origin.weekday()) % 7 or 7)).date()
        at_seven = datetime.combine(monday, datetime.min.time()).replace(hour=7)
        attendance_test.move_clock(run, at_seven)
        status, roster = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/employees', token=token)
        self.assertEqual(status, 200, roster)
        employees = [item['id'] for item in roster['employees'][:2]]
        day = origin.date() - timedelta(days=1)
        seeds = []
        while day < monday:
            if day.weekday() < 5:
                for employee in employees:
                    stamp = day.isoformat() + ' 06:00:00'
                    seeds.append("INSERT INTO SC_Data.TDAAttendance (ID,RunID,EmployeeID,WorkDate,Status,OvertimeHistory,StartedAt,DecidedAt) VALUES ('" + uuid.uuid4().hex + "','" + run_id + "','" + employee + "',CAST('" + day.isoformat() + "' AS DATE),'PRESENT',0,CAST('" + stamp + "' AS TIMESTAMP),CAST('" + stamp + "' AS TIMESTAMP))")
            day += timedelta(days=1)
        if seeds:
            fixture.sql_batch(seeds)
        source = 'TDA-WORK-ABSENT-' + suffix
        try:
            status, attendance = fixture.api.rest_request('POST', '/game-runs/' + run_id + '/attendance/' + monday.isoformat() + '/1', {}, token)
            self.assertEqual(status, 200, attendance)
            self.assertTrue(all(item['status'] == 'ABSENT' for item in attendance['employees']))
            fixture.sql_batch(["INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES ('" + source + "','" + run_id + "','ENVIRONMENT_INSPECTION',CAST('" + at_seven.strftime('%Y-%m-%d %H:%M:%S') + "' AS TIMESTAMP),'PENDING','{}')"])
            path = '/game-runs/' + run_id + '/warehouse-tasks'
            status, task = fixture.api.rest_request('POST', path, {'requestId': 'absent-' + suffix, 'type': 'ENV_INSPECTION', 'sourceId': source, 'weightKg': 10}, token)
            self.assertEqual(status, 201, task)
            clock = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-work-clock:' + run_id).hex
            stamp = at_seven.strftime('%Y-%m-%d %H:%M:%S')
            fixture.sql_batch(["UPDATE SC_Data.TDAWarehouseTask SET CreatedAt=CAST('" + stamp + "' AS TIMESTAMP) WHERE ID='" + task['taskId'] + "'",
                               "UPDATE SC_Data.TDASimulationEvent SET ScheduledAt=CAST('" + stamp + "' AS TIMESTAMP) WHERE ID='" + clock + "'"])
            attendance_test.move_clock(run, at_seven + timedelta(hours=1))
            status, result = fixture.api.rest_request('POST', path + '/tick', {}, token)
            self.assertEqual(status, 200, result)
            self.assertEqual(result['completedTasks'], [])
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDATaskWork WHERE RunID='" + run_id + "'"), 0)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAWarehouseTask WHERE ID='" + task['taskId'] + "' AND Status='WAITING' AND ProgressFine=0"), 1)
        finally:
            updates = ["UPDATE SC_Data.TDAWarehouseTask SET Status='CANCELLED' WHERE RunID='" + run_id + "'",
                       "UPDATE SC_Data.TDASimulationEvent SET Status='CANCELLED' WHERE ID='" + source + "'"]
            updates.extend("UPDATE SC_Data.TDAAlert SET CommunicatedAt=CURRENT_TIMESTAMP WHERE AlertType='STAFF_ABSENCE' AND Message LIKE '%" + employee + "%' AND CommunicatedAt IS NULL" for employee in employees)
            fixture.sql_batch(updates)

    def test_two_employees_finish_two_ten_kg_tasks_in_one_hour(self):
        status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        suffix = uuid.uuid4().hex
        status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-WORK-' + suffix, 'durationSeconds': 20000, 'hourSeconds': 60}, token)
        self.assertEqual(status, 201, run)
        run_id = run['runId']
        status, config = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/settings', token=token)
        self.assertEqual(status, 200, config)
        config['configuration']['settings']['ABSENCE_BASE_PROBABILITY']['value'] = '0'
        config['configuration']['settings']['ABSENCE_INCREASE_PER_OVERTIME_HOUR']['value'] = '0'
        config['configuration']['settings']['PRODUCTIVITY_KG_PER_HOUR']['value'] = '10'
        snapshot = json.dumps(config['configuration'], separators=(',', ':')).replace("'", "''")
        fixture.sql_batch(["UPDATE SC_Data.TDAGameRun SET SettingsSnapshot='" + snapshot + "' WHERE ID='" + run_id + "'"])
        origin = datetime.fromisoformat(run['simulatedStart'])
        monday = (origin + timedelta(days=(7 - origin.weekday()) % 7 or 7)).date()
        at_seven = datetime.combine(monday, datetime.min.time()).replace(hour=7)
        attendance_test.move_clock(run, at_seven)
        # If run on a weekday, seed only this fixture's earlier completed shifts.
        status, roster = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/employees', token=token)
        self.assertEqual(status, 200, roster)
        employees = [item['id'] for item in roster['employees'][:2]]
        day = origin.date() - timedelta(days=1)
        seeds = []
        while day < monday:
            if day.weekday() < 5:
                for employee in employees:
                    stamp = day.isoformat() + ' 06:00:00'
                    seeds.append("INSERT INTO SC_Data.TDAAttendance (ID,RunID,EmployeeID,WorkDate,Status,OvertimeHistory,StartedAt,DecidedAt) VALUES ('" + uuid.uuid4().hex + "','" + run_id + "','" + employee + "',CAST('" + day.isoformat() + "' AS DATE),'PRESENT',0,CAST('" + stamp + "' AS TIMESTAMP),CAST('" + stamp + "' AS TIMESTAMP))")
            day += timedelta(days=1)
        if seeds:
            fixture.sql_batch(seeds)
        status, attendance = fixture.api.rest_request('POST', '/game-runs/' + run_id + '/attendance/' + monday.isoformat() + '/1', {}, token)
        self.assertEqual(status, 200, attendance)
        self.assertEqual([x['status'] for x in attendance['employees']], ['PRESENT', 'PRESENT'])
        path = '/game-runs/' + run_id + '/warehouse-tasks'
        source_ids = ['TDA-WORK-SOURCE-' + str(index) + '-' + suffix for index in (1, 2)]
        task_ids = []
        try:
            fixture.sql_batch(["INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES ('" + source + "','" + run_id + "','ENVIRONMENT_INSPECTION',CAST('" + at_seven.strftime('%Y-%m-%d %H:%M:%S') + "' AS TIMESTAMP),'PENDING','{}')" for source in source_ids])
            for index, source in enumerate(source_ids):
                status, task = fixture.api.rest_request('POST', path, {'requestId': 'task-' + str(index) + '-' + suffix,
                            'type': 'ENV_INSPECTION', 'sourceId': source, 'weightKg': 10}, token)
                self.assertEqual(status, 201, task)
                task_ids.append(task['taskId'])
            clock = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-work-clock:' + run_id).hex
            stamp = at_seven.strftime('%Y-%m-%d %H:%M:%S')
            fixture.sql_batch(["UPDATE SC_Data.TDAWarehouseTask SET CreatedAt=CAST('" + stamp + "' AS TIMESTAMP) WHERE RunID='" + run_id + "'",
                               "UPDATE SC_Data.TDASimulationEvent SET ScheduledAt=CAST('" + stamp + "' AS TIMESTAMP) WHERE ID='" + clock + "'"])
            attendance_test.move_clock(run, at_seven + timedelta(hours=1))
            status, result = fixture.api.rest_request('POST', path + '/tick', {}, token)
            self.assertEqual(status, 200, result)
            self.assertEqual(set(result['completedTasks']), set(task_ids))
            self.assertFalse(result['workIsPhysicalCompletion'])
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAWarehouseTask WHERE RunID='" + run_id + "' AND Status='WORK_DONE' AND ProgressFine=10"), 2)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDATaskWork WHERE RunID='" + run_id + "' AND EndedAt IS NOT NULL"), 4)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDASimulationEvent WHERE RunID='" + run_id + "' AND EventType='ENVIRONMENT_INSPECTION' AND Status='PENDING'"), 2)
            status, again = fixture.api.rest_request('POST', path + '/tick', {}, token)
            self.assertEqual(status, 200, again)
            self.assertEqual(again['completedTasks'], [])
            reception_source = 'TDA-WORK-RECEIVE-' + suffix
            urgent_source = 'TDA-WORK-URGENT-' + suffix
            fixture.sql_batch([
                "INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES ('" + reception_source + "','" + run_id + "','RECEIVING_WAIT',CAST('" + stamp + "' AS TIMESTAMP),'PENDING','{}')",
                "INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES ('" + urgent_source + "','" + run_id + "','ENVIRONMENT_INSPECTION',CAST('" + stamp + "' AS TIMESTAMP),'PENDING','{}')",
            ])
            status, reception = fixture.api.rest_request('POST', path, {'requestId': 'reception-' + suffix, 'type': 'RECEIVING', 'sourceId': reception_source, 'weightKg': 20}, token)
            self.assertEqual(status, 201, reception)
            attendance_test.move_clock(run, at_seven + timedelta(hours=1, minutes=15))
            self.assertEqual(fixture.api.rest_request('POST', path + '/tick', {}, token)[0], 200)
            priority_path = '/game-runs/' + run_id + '/team-priorities/1'
            status, priority = fixture.api.rest_request('PUT', priority_path, {'priority': 'PREPARATION'}, token)
            self.assertEqual(status, 200, priority)
            status, urgent = fixture.api.rest_request('POST', path, {'requestId': 'urgent-' + suffix, 'type': 'ENV_INSPECTION', 'sourceId': urgent_source, 'weightKg': 10}, token)
            self.assertEqual(status, 201, urgent)
            attendance_test.move_clock(run, at_seven + timedelta(hours=1, minutes=45))
            status, result = fixture.api.rest_request('POST', path + '/tick', {}, token)
            self.assertEqual(status, 200, result)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAWarehouseTask WHERE ID='" + reception['taskId'] + "' AND Status='ACTIVE' AND ProgressFine>0 AND ProgressFine<20"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAWarehouseTask WHERE ID='" + urgent['taskId'] + "' AND Status='WAITING' AND ProgressFine=0"), 1)
            attendance_test.move_clock(run, at_seven + timedelta(hours=2, minutes=45))
            status, result = fixture.api.rest_request('POST', path + '/tick', {}, token)
            self.assertEqual(status, 200, result)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAWarehouseTask WHERE ID IN ('" + reception['taskId'] + "','" + urgent['taskId'] + "') AND Status='WORK_DONE'"), 2)
        finally:
            fixture.sql_batch(["UPDATE SC_Data.TDAWarehouseTask SET Status='CANCELLED' WHERE RunID='" + run_id + "'",
                               "UPDATE SC_Data.TDASimulationEvent SET Status='CANCELLED' WHERE RunID='" + run_id + "' AND EventType IN ('ENVIRONMENT_INSPECTION','RECEIVING_WAIT')"])


if __name__ == '__main__':
    unittest.main()
