"""Compare complete weekly profits and retain idempotent alerts in real IRIS."""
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


class ProfitabilityAlertTests(unittest.TestCase):
    def test_completed_weeks_decrease_and_incomplete_data(self):
        status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-PROFIT-' + uuid.uuid4().hex, 'durationSeconds': 40000, 'hourSeconds': 60}, token)
        self.assertEqual(status, 201, run)
        run_id = run['runId']
        status, config = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/settings', token=token)
        self.assertEqual(status, 200, config)
        for key in ('BASE_HOURLY_WAGE', 'OVERTIME_PREMIUM', 'STORAGE_USD_PER_KG_HOUR'):
            config['configuration']['settings'][key]['value'] = '0'
        snapshot = json.dumps(config['configuration'], separators=(',', ':')).replace("'", "''")
        status, roster = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/employees', token=token)
        self.assertEqual(status, 200, roster)
        origin = datetime.fromisoformat(run['simulatedStart'])
        first_monday = (origin + timedelta(days=(7-origin.weekday()) % 7 or 7)).date()
        target = datetime.combine(first_monday + timedelta(days=21), datetime.min.time()).replace(minute=5)
        attendance_test.move_clock(run, target)
        statements = ["UPDATE SC_Data.TDAGameRun SET SettingsSnapshot='" + snapshot + "' WHERE ID='" + run_id + "'", "UPDATE SC_Data.TDAStorageSegment SET RateUSDPerKgHour=0 WHERE RunID='" + run_id + "'"]
        day = origin.date() - timedelta(days=2)
        while day < target.date():
            if day.weekday() < 5:
                for employee in roster['employees']:
                    at = day.isoformat() + (' 06:00:00' if employee['team'] == 1 else ' 14:00:00')
                    statements.append("INSERT INTO SC_Data.TDAAttendance (ID,RunID,EmployeeID,WorkDate,Status,OvertimeHistory,StartedAt,DecidedAt) VALUES ('" + uuid.uuid4().hex + "','" + run_id + "','" + employee['id'] + "',CAST('" + day.isoformat() + "' AS DATE),'PRESENT',0,CAST('" + at + "' AS TIMESTAMP),CAST('" + at + "' AS TIMESTAMP))")
            day += timedelta(days=1)
        for offset, revenue in ((4,100), (11,50), (18,75)):
            package, shipment, line, item = (uuid.uuid4().hex for _ in range(4))
            at = (first_monday + timedelta(days=offset)).isoformat() + ' 10:00:00'
            statements += [
                "INSERT INTO SC_Data.SalesShipment (uid,status) VALUES ('" + shipment + "','Delivered')",
                "INSERT INTO SC_Data.SalesShipmentLine (uid,salesShipmentId,lineNumber,value,valueCurrency) VALUES ('" + line + "','" + shipment + "','1'," + str(revenue) + ",'USD')",
                "INSERT INTO SC_Data.TDAOrderPackage (ID,RunID,OrderID,Status,WeightKg,CreatedAt,PickedUpAt,ShipmentID) VALUES ('" + package + "','" + run_id + "','TEST-" + package + "','SHIPPED',1,CAST('" + at + "' AS TIMESTAMP),CAST('" + at + "' AS TIMESTAMP),'" + shipment + "')",
                "INSERT INTO SC_Data.TDAOrderPackageItem (ID,PackageID,SalesOrderLineID,InventoryID,ProductID,Quantity,UnitWeightKg,UnitPrice,Currency) VALUES ('" + item + "','" + package + "','TESTLINE','TESTINV','TESTPRODUCT',1,1,0,'USD')",
            ]
        issue = uuid.uuid4().hex
        statements.append("INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES ('" + issue + "','" + run_id + "','STORAGE_ISSUE',CAST('" + run['simulatedStart'] + "' AS TIMESTAMP),'OPEN','{}')")
        fixture.sql_batch(statements)
        path = '/game-runs/' + run_id + '/profitability/check'
        try:
            status, deferred = fixture.api.rest_request('POST', path, {}, token)
            self.assertEqual(status, 200, deferred)
            self.assertIn('WEEK', deferred['deferred'])
            self.assertEqual(deferred['alertsCreated'], 0)
            fixture.sql_batch(["UPDATE SC_Data.TDASimulationEvent SET Status='RESOLVED' WHERE ID='" + issue + "'"])
            status, result = fixture.api.rest_request('POST', path, {}, token)
            self.assertEqual(status, 200, result)
            self.assertIn('WEEK', result['periods'])
            self.assertEqual(result['periods'].count('WEEK'), 2)
            self.assertEqual(result['alertsCreated'], 4)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAAlert WHERE AlertType='PROFITABILITY_DECLINE' AND Message LIKE '%" + run_id + "%'") , 4)
            status, repeated = fixture.api.rest_request('POST', path, {}, token)
            self.assertEqual(status, 200, repeated)
            self.assertEqual((repeated['processed'], repeated['alertsCreated']), (0,0))
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAAlert WHERE AlertType='PROFITABILITY_DECLINE' AND Message LIKE '%" + run_id + "%'") , 4)
        finally:
            fixture.sql_batch(["UPDATE SC_Data.TDAOrderPackage SET Status='CANCELLED' WHERE RunID='" + run_id + "'", "UPDATE SC_Data.TDASimulationEvent SET Status='RESOLVED' WHERE ID='" + issue + "'"])


if __name__ == '__main__':
    unittest.main()
