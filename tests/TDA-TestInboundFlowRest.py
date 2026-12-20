"""Exercise the complete inbound state machine with test-only completed work."""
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
spec = importlib.util.spec_from_file_location('attendance_test', Path(__file__).with_name('TDA-TestAttendanceRest.py'))
attendance_test = importlib.util.module_from_spec(spec)
spec.loader.exec_module(attendance_test)


class InboundFlowTests(unittest.TestCase):
    def test_receiving_repair_sample_and_putaway(self):
        self.exercise('1')

    def test_undamaged_receipt_skips_repair(self):
        self.exercise('0')

    def test_receipt_and_repair_work_are_driven_by_employees(self):
        self.exercise('1', actual_work=True)

    def exercise(self, probability, actual_work=False):
        suffix = uuid.uuid4().hex
        product, association = 'TDA-INBOUND-' + suffix, 'TDA-INBOUND-PS-' + suffix
        fixture.sql_batch([
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + product + "','Inbound workflow test','EACH')",
            "INSERT INTO SC_Data.ProductSupplier (uid,productId,supplierId,unitPrice,currency,unitOfMeasure,leadTime,leadTimeUnit) VALUES ('" + association + "','" + product + "','ARSENAL',10,'USD','EACH',1,'DAY')",
            "INSERT INTO SC_Data.TDAProductSupplierWeight (ProductSupplierID,UnitWeightKg,Source) VALUES ('" + association + "',0.1,'TEST')",
        ])
        status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-INBOUND-' + suffix, 'durationSeconds': 20000 if actual_work else 600, 'hourSeconds': 60 if actual_work else 1}, token)
        self.assertEqual(status, 201, run)
        run_id = run['runId']
        status, config = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/settings', token=token)
        self.assertEqual(status, 200, config)
        config['configuration']['settings']['INBOUND_DAMAGE_PROBABILITY']['value'] = probability
        snapshot = json.dumps(config['configuration'], separators=(',', ':')).replace("'", "''")
        fixture.sql_batch(["UPDATE SC_Data.TDAGameRun SET SettingsSnapshot='" + snapshot + "' WHERE ID='" + run_id + "'"])
        scheduled = (datetime.fromisoformat(run['simulatedStart']) + timedelta(hours=2)).strftime('%Y-%m-%d %H:%M:%S')
        body = {'requestId': 'inbound-' + suffix, 'productId': product, 'supplierId': 'ARSENAL', 'unit': 'EACH', 'quantity': 50, 'scheduledAt': scheduled}
        base = '/game-runs/' + run_id + '/supplier-orders'
        order_id = event_id = delivery_id = waiting_id = None
        try:
            status, created = fixture.api.rest_request('POST', base, body, token)
            self.assertEqual(status, 201, created)
            order_id, event_id = created['orderId'], created['eventId']
            if actual_work:
                fixture.sql_batch(["UPDATE SC_Data.TDASimulationEvent SET ScheduledAt=CAST('" + run['simulatedStart'] + "' AS TIMESTAMP) WHERE ID='" + event_id + "'"])
            else:
                time.sleep(2.2)
            status, sent = fixture.api.rest_request('POST', base + '/dispatch-due', {}, token)
            self.assertEqual(status, 200, sent)
            delivery_id = sent['deliveryEventId']
            fixture.sql_batch(["UPDATE SC_Data.TDASimulationEvent SET ScheduledAt=CAST('" + run['simulatedStart'] + "' AS TIMESTAMP) WHERE ID='" + delivery_id + "'"])
            status, arrival = fixture.api.rest_request('POST', base + '/process-arrivals', {}, token)
            self.assertEqual(status, 200, arrival)
            waiting_id, task_id = arrival['waitingEventId'], arrival['workTaskId']
            if actual_work:
                origin = datetime.fromisoformat(run['simulatedStart'])
                monday = (origin + timedelta(days=(7-origin.weekday()) % 7 or 7)).date()
                status, roster = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/employees', token=token)
                self.assertEqual(status, 200, roster)
                statements = []
                for employee in roster['employees']:
                    if employee['team'] == 1:
                        at = monday.isoformat() + ' 06:00:00'
                        statements.append("INSERT INTO SC_Data.TDAAttendance (ID,RunID,EmployeeID,WorkDate,Status,OvertimeHistory,StartedAt,DecidedAt) VALUES ('" + uuid.uuid4().hex + "','" + run_id + "','" + employee['id'] + "',CAST('" + monday.isoformat() + "' AS DATE),'PRESENT',0,CAST('" + at + "' AS TIMESTAMP),CAST('" + at + "' AS TIMESTAMP))")
                fixture.sql_batch(statements)
                work_time = [datetime.combine(monday, datetime.min.time()).replace(hour=10)]
                def finish(item):
                    attendance_test.move_clock(run, work_time[0])
                    status, outcome = fixture.api.rest_request('POST', '/game-runs/' + run_id + '/warehouse-tasks/tick', {}, token)
                    self.assertEqual(status, 200, outcome)
                    self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAWarehouseTask WHERE ID='" + item + "' AND Status='WORK_DONE'"), 1)
                    self.assertGreater(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDATaskWork WHERE TaskID='" + item + "' AND CompletedKg>0"), 0)
                    work_time[0] += timedelta(hours=1)
            else:
                finish = self.finish
            path = '/game-runs/' + run_id + '/receiving/process'
            self.assertEqual(fixture.api.rest_request('POST', path, {}, token)[1]['processed'], 0)
            finish(task_id)
            status, checked = fixture.api.rest_request('POST', path, {}, token)
            self.assertEqual(status, 200, checked)
            self.assertEqual((checked['stage'], checked['damagedQuantity'], checked['sampleQuantity']), ('REPAIR' if probability == '1' else 'PUTAWAY', 50 if probability == '1' else 0, 1))
            manual = {'supplierId': 'ARSENAL', 'shipmentId': arrival['shipmentId'], 'lines': [{'productId': product, 'unit': 'EACH', 'expected': 1, 'counted': 1, 'accepted': 1, 'rejected': 0, 'condition': 'GOOD'}]}
            self.assertEqual(fixture.api.rest_request('POST', '/receipts', manual, token)[0], 409)
            self.assertEqual(fixture.sql_count("SELECT COALESCE(SUM(i.quantity),0) FROM SC_Data.ProductInventory i JOIN SC_Data.TDAStorageCell c ON c.ID=i.locationNumber WHERE i.productId='" + product + "' AND c.AreaID='SAMPLE'"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAStorageSegment s JOIN SC_Data.ProductInventory i ON i.uid=s.InventoryID WHERE s.RunID='" + run_id + "' AND i.productId='" + product + "'"), 0)
            self.assertEqual(fixture.sql_count("SELECT COALESCE(SUM(i.quantity),0) FROM SC_Data.ProductInventory i JOIN SC_Data.TDAStorageCell c ON c.ID=i.locationNumber WHERE i.productId='" + product + "' AND c.AreaID IN ('A','B')"), 0)
            self.assertEqual(fixture.api.rest_request('POST', path, {}, token)[1]['processed'], 0)
            if probability == '1':
                finish(checked['nextTaskId'])
                status, repaired = fixture.api.rest_request('POST', path, {}, token)
                self.assertEqual(status, 200, repaired)
                self.assertEqual(repaired['stage'], 'PUTAWAY')
                putaway_task = repaired['nextTaskId']
            else:
                putaway_task = checked['nextTaskId']
            finish(putaway_task)
            status, placed = fixture.api.rest_request('POST', path, {}, token)
            self.assertEqual(status, 200, placed)
            self.assertEqual(placed['stage'], 'COMPLETE')
            self.assertEqual(fixture.sql_count("SELECT COALESCE(SUM(i.quantity),0) FROM SC_Data.ProductInventory i JOIN SC_Data.TDAStorageCell c ON c.ID=i.locationNumber WHERE i.productId='" + product + "' AND c.AreaID IN ('A','B')"), 50)
            self.assertEqual(fixture.sql_count("SELECT COALESCE(SUM(i.quantity),0) FROM SC_Data.ProductInventory i JOIN SC_Data.TDAStorageCell c ON c.ID=i.locationNumber WHERE i.productId='" + product + "' AND c.AreaID='SAMPLE'"), 0)
            self.assertEqual(fixture.sql_count("SELECT COALESCE(SUM(s.Quantity),0) FROM SC_Data.TDAStorageSegment s JOIN SC_Data.ProductInventory i ON i.uid=s.InventoryID WHERE s.RunID='" + run_id + "' AND i.productId='" + product + "' AND s.EndedAt IS NULL"), 50)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAGoodsReceipt WHERE ID='" + checked['receiptId'] + "' AND StatusCode='COMPLETE'"), 1)
            self.assertEqual(fixture.api.rest_request('POST', path, {}, token)[1]['processed'], 0)
        finally:
            updates = ["UPDATE SC_Data.ProductInventory SET quantity=0,quantityReserved=0 WHERE productId='" + product + "'", "UPDATE SC_Data.TDAWarehouseTask SET Status='CANCELLED' WHERE RunID='" + run_id + "'"]
            if order_id:
                updates.append("UPDATE SC_Data.PurchaseOrder SET orderStatus='Cancelled' WHERE uid='" + order_id + "'")
            for eid in (event_id, delivery_id, waiting_id):
                if eid:
                    updates.append("UPDATE SC_Data.TDASimulationEvent SET Status='CANCELLED' WHERE ID='" + eid + "'")
            fixture.sql_batch(updates)

    @staticmethod
    def finish(task_id):
        fixture.sql_batch(["UPDATE SC_Data.TDAWarehouseTask SET Status='WORK_DONE',ProgressFine=WeightKg,CompletedKg=WeightKg,CompletedAt=CURRENT_TIMESTAMP WHERE ID='" + task_id + "'"])


if __name__ == '__main__':
    unittest.main()
