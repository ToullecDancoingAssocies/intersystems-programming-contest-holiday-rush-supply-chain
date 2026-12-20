"""Verify FEFO allocation, contention and staff preparation using real IRIS."""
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


class PreparationTests(unittest.TestCase):
    def test_fefo_contention_quarantine_and_work(self):
        self.exercise(False)

    def test_oversized_package_gets_dedicated_visit(self):
        self.exercise(True)

    def test_quarantined_allocation_is_replanned_after_inspection(self):
        self.exercise(False, environmental_reallocation=True)

    def exercise(self, oversized, environmental_reallocation=False):
        suffix = uuid.uuid4().hex
        parent, product, bom, association, first, second = ('TDA-' + kind + '-' + suffix for kind in ('PKGPARENT','PKGPART','PKGBOM','PKGPS','PKGLOT1','PKGLOT2'))
        unit_weight = 20 if oversized else 1
        fixture.sql_batch([
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + parent + "','Preparation assortment test','EACH')",
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + product + "','Preparation component test','EACH')",
            "INSERT INTO SC_Data.StockReservation (uid,salesOrderId,salesOrderLineId,productId,locationId,quantity,unitOfMeasureId,reservedAt,status) SELECT '" + suffix + "','LEGACY','LEGACY','" + product + "','LOC-WARE-001',99,ID,CURRENT_TIMESTAMP,'Open' FROM SC_Data.UnitOfMeasure WHERE Code='EACH'",
            "INSERT INTO SC_Data.ProductSupplier (uid,productId,supplierId,unitPrice,currency,unitOfMeasure) VALUES ('" + association + "','" + product + "','ARSENAL',10,'USD','EACH')",
            "INSERT INTO SC_Data.TDAProductSupplierWeight (ProductSupplierID,UnitWeightKg,Source) VALUES ('" + association + "'," + str(unit_weight) + ",'TEST')",
            "INSERT INTO SC_Data.BOM (uid,productId,itemId,quantity,unitOfMeasure,isAlternate) VALUES ('" + bom + "','" + parent + "','" + product + "',2,'EACH',0)",
            *["INSERT INTO SC_Data.ProductInventory (uid,productId,siteLocationId,locationNumber,quantity,quantityUom,lotNumber,expirationDate,storageDate) VALUES ('" + stock + "','" + product + "','LOC-WARE-001','A-003'," + str(quantity) + ",'EACH','TEST',CAST('" + expiry + " 00:00:00' AS TIMESTAMP),CAST('2026-01-01 00:00:00' AS TIMESTAMP))" for stock, quantity, expiry in ((first, 3, '2035-01-01'), (second, 7, '2036-01-01'))],
            *["INSERT INTO SC_Data.TDAInventoryProvenance (InventoryID,ProductSupplierID,UnitWeightKg,UnitPrice,Currency,Source) VALUES ('" + stock + "','" + association + "'," + str(unit_weight) + ",10,'USD','TEST')" for stock in (first, second)],
        ])
        self.addCleanup(fixture.sql_batch, ["DELETE FROM SC_Data.StockReservation WHERE uid='" + suffix + "'"])
        self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.StockReservation WHERE uid='" + suffix + "'"), 1)
        token, run_id, orders = None, None, []
        block = 'TDA-BLOCK-' + suffix
        try:
            status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
            self.assertEqual(status, 200, login)
            token = login['access_token']
            status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-PKG-' + suffix, 'durationSeconds': 20000, 'hourSeconds': 60}, token)
            self.assertEqual(status, 201, run)
            run_id = run['runId']
            for i in range(2):
                event = {'id': 'pkg-' + str(i) + '-' + suffix, 'type': 'customer_order', 'sendStep': 0, 'requestedDeliveryStep': 1, 'customerId': 'DAVOUT', 'lines': [{'productId': parent, 'quantity': 4}]}
                status, result = fixture.api.rest_request('POST', '/game-runs/' + run_id + '/orders', {'event': event}, token)
                self.assertEqual(status, 201, result)
                orders.append(result['orderId'])
            # A scoring-only confirmation must not release stock before physical pickup.
            self.assertEqual(fixture.api.rest_request('POST', '/game-runs/' + run_id + '/orders/' + orders[0] + '/pickup', {}, token)[0], 200)
            self.assertEqual(fixture.sql_count("SELECT SUM(quantityReserved) FROM SC_Data.ProductInventory WHERE productId='" + product + "'"), 16)
            path = '/game-runs/' + run_id + '/preparations/process'
            status, created = fixture.api.rest_request('POST', path, {}, token)
            self.assertEqual(status, 200, created)
            self.assertEqual(created['stage'], 'PREPARING')
            if created['orderId'] != orders[0]:
                self.assertEqual(fixture.api.rest_request('POST', '/game-runs/' + run_id + '/orders/' + created['orderId'] + '/pickup', {}, token)[0], 200)
            package, task = created['packageId'], created['taskId']
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAOrderPackageItem WHERE PackageID='" + package + "' AND InventoryID='" + first + "' AND Quantity=3"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAOrderPackageItem WHERE PackageID='" + package + "' AND InventoryID='" + second + "' AND Quantity=5"), 1)
            self.assertEqual(fixture.api.rest_request('POST', path, {}, token)[1]['processed'], 0)
            status, next_lot = fixture.api.rest_request('GET', '/next-expiring-lot/' + product + '/2029-01-01?purpose=preparation', token=token)
            self.assertEqual(status, 200, next_lot)
            self.assertEqual((next_lot['inventoryId'], next_lot['availableQuantity']), (second, 2))
            self.assertEqual(fixture.sql_count("SELECT SUM(quantity) FROM SC_Data.ProductInventory WHERE productId='" + product + "'"), 10)
            self.assertEqual(fixture.sql_count("SELECT SUM(quantityReserved) FROM SC_Data.ProductInventory WHERE productId='" + product + "'"), 16)
            fixture.sql_batch(["INSERT INTO SC_Data.TDAInventoryBlock (ID,InventoryID,BlockType,Active,Reason,ReadingID,ChangedAt) VALUES ('" + block + "','" + first + "','ENVIRONMENT',1,'TEST',NULL,CURRENT_TIMESTAMP)"])
            status, roster = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/employees', token=token)
            self.assertEqual(status, 200, roster)
            origin = datetime.fromisoformat(run['simulatedStart'])
            monday = (origin + timedelta(days=(7-origin.weekday()) % 7 or 7)).date()
            day = origin.date() - timedelta(days=2)
            statements = []
            while day <= monday:
                if day.weekday() < 5:
                    for employee in roster['employees']:
                        at = day.isoformat() + (' 06:00:00' if employee['team'] == 1 else ' 14:00:00')
                        statements.append("INSERT INTO SC_Data.TDAAttendance (ID,RunID,EmployeeID,WorkDate,Status,OvertimeHistory,StartedAt,DecidedAt) VALUES ('" + uuid.uuid4().hex + "','" + run_id + "','" + employee['id'] + "',CAST('" + day.isoformat() + "' AS DATE),'PRESENT',0,CAST('" + at + "' AS TIMESTAMP),CAST('" + at + "' AS TIMESTAMP))")
                day += timedelta(days=1)
            fixture.sql_batch(statements)
            attendance_test.move_clock(run, datetime.combine(monday, datetime.min.time()).replace(hour=10))
            status, tick = fixture.api.rest_request('POST', '/game-runs/' + run_id + '/warehouse-tasks/tick', {}, token)
            self.assertEqual(status, 200, tick)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDATaskWork WHERE TaskID='" + task + "'"), 0)
            if environmental_reallocation:
                status, config = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/settings', token=token)
                self.assertEqual(status, 200, config)
                config['configuration']['settings']['HUMIDITY_LOSS_PROBABILITY']['value'] = '0'
                config['configuration']['settings']['HUMIDITY_REPAIR_PROBABILITY']['value'] = '0'
                snapshot = json.dumps(config['configuration'], separators=(',', ':')).replace("'", "''")
                env_event, env_task = uuid.uuid4().hex, uuid.uuid4().hex
                at = monday.isoformat() + ' 10:00:00'
                payload = json.dumps({'inventoryId': first, 'productId': product, 'readingId': None, 'quantity': '3', 'unitWeightKg': '1'}, separators=(',', ':'))
                fixture.sql_batch(["UPDATE SC_Data.TDAGameRun SET SettingsSnapshot='" + snapshot + "' WHERE ID='" + run_id + "'", "INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES ('" + env_event + "','" + run_id + "','ENVIRONMENT_INSPECTION',CAST('" + at + "' AS TIMESTAMP),'PENDING','" + payload + "')", "INSERT INTO SC_Data.TDAWarehouseTask (ID,RunID,RequestID,TaskType,SourceID,WeightKg,CompletedKg,ProgressFine,Status,CreatedAt) VALUES ('" + env_task + "','" + run_id + "','" + env_task + "','ENV_INSPECTION','" + env_event + "',3,3,3,'WORK_DONE',CAST('" + at + "' AS TIMESTAMP))"])
                status, inspection = fixture.api.rest_request('POST', '/game-runs/' + run_id + '/environment-inspections/process', {}, token)
                self.assertEqual(status, 200, inspection)
                self.assertEqual(inspection.get('good'), 3, inspection)
                self.assertEqual(inspection['stage'], 'COMPLETE')
                self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAOrderPackage WHERE ID='" + package + "' AND Status='CANCELLED'"), 1)
                status, replanned = fixture.api.rest_request('POST', path, {}, token)
                self.assertEqual(status, 200, replanned)
                self.assertEqual(replanned['stage'], 'PREPARING')
                self.assertNotEqual(replanned['packageId'], package)
                package, task = replanned['packageId'], replanned['taskId']
                self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAOrderPackageItem WHERE PackageID='" + package + "' AND InventoryID='" + inspection['goodInventoryId'] + "' AND Quantity=3"), 1)
            else:
                fixture.sql_batch(["UPDATE SC_Data.TDAInventoryBlock SET Active=0 WHERE ID='" + block + "'"])
            attendance_test.move_clock(run, datetime.combine(monday, datetime.min.time()).replace(hour=11))
            if oversized:
                fixture.sql_batch(["UPDATE SC_Data.TDAWarehouseTask SET Status='WORK_DONE',ProgressFine=WeightKg,CompletedKg=WeightKg WHERE ID='" + task + "'"])
            status, tick = fixture.api.rest_request('POST', '/game-runs/' + run_id + '/warehouse-tasks/tick', {}, token)
            self.assertEqual(status, 200, tick)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAWarehouseTask WHERE ID='" + task + "' AND Status='WORK_DONE'"), 1)
            if not oversized:
                self.assertGreater(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDATaskWork WHERE TaskID='" + task + "' AND CompletedKg>0"), 0)
            status, done = fixture.api.rest_request('POST', path, {}, token)
            self.assertEqual(status, 200, done)
            self.assertEqual(done['stage'], 'READY')
            status, listing = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/packages', token=token)
            self.assertEqual(status, 200, listing)
            active_package = next(item for item in listing['packages'] if item['packageId'] == package)
            self.assertEqual(active_package['status'], 'READY')
            self.assertEqual(fixture.sql_count("SELECT SUM(quantity) FROM SC_Data.ProductInventory WHERE productId='" + product + "'"), 10)
            carrier_path = '/game-runs/' + run_id + '/carrier-requests'
            if oversized:
                status, requested = fixture.api.rest_request('POST', carrier_path + '/automatic', {}, token)
                self.assertEqual(status, 200, requested)
                self.assertEqual((requested['visitType'], requested['oversizedPackageId']), ('OVERSIZED', package))
            else:
                request = {'requestId': 'pickup-' + suffix, 'carrierId': 'CAR001', 'trigger': 'AUTOMATIC', 'visitType': 'STANDARD'}
                status, requested = fixture.api.rest_request('POST', carrier_path, request, token)
                self.assertEqual(status, 201, requested)
            status, sent = fixture.api.rest_request('POST', carrier_path + '/dispatch-due', {}, token)
            self.assertEqual(status, 200, sent)
            visit_id = sent['visitEventId']
            status, details = fixture.api.rest_request('GET', '/game-runs/' + run_id, token=token)
            self.assertEqual(status, 200, details)
            fixture.sql_batch(["UPDATE SC_Data.TDASimulationEvent SET ScheduledAt=CAST('" + details['simulatedNow'] + "' AS TIMESTAMP) WHERE ID='" + visit_id + "'"])
            status, visit = fixture.api.rest_request('POST', carrier_path + '/process-arrivals', {}, token)
            self.assertEqual(status, 200, visit)
            self.assertEqual(visit['processed'], 1)
            attendance_test.move_clock(run, datetime.combine(monday, datetime.min.time()).replace(hour=12))
            self.assertEqual(fixture.api.rest_request('POST', '/game-runs/' + run_id + '/warehouse-tasks/tick', {}, token)[0], 200)
            handover_path = carrier_path + '/process-handovers'
            status, handover = fixture.api.rest_request('POST', handover_path, {}, token)
            self.assertEqual(status, 200, handover)
            self.assertEqual((handover['processed'], handover['staffPresent'], len(handover['collectedPackages'])), (1, True, 1))
            self.assertEqual(handover['collectedPackages'][0]['packageId'], package)
            shipment = handover['collectedPackages'][0]['shipmentId']
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.SalesShipmentLine WHERE salesShipmentId='" + shipment + "' AND productId='" + parent + "' AND quantityShipped=4"), 1)
            self.assertEqual(fixture.sql_count("SELECT SUM(quantity) FROM SC_Data.ProductInventory WHERE productId='" + product + "'"), 2)
            self.assertEqual(fixture.sql_count("SELECT SUM(quantityReserved) FROM SC_Data.ProductInventory WHERE productId='" + product + "'"), 8)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.SalesOrder WHERE uid='" + handover['collectedPackages'][0]['orderId'] + "' AND orderStatus='Delivered'"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAGameOrder WHERE ID='" + handover['collectedPackages'][0]['orderId'] + "' AND PickupBy='SIM-CARRIER'"), 1)
            self.assertEqual(fixture.api.rest_request('POST', handover_path, {}, token)[1]['processed'], 0)
            status, finance = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/financials', token=token)
            self.assertEqual(status, 200, finance)
            self.assertFalse(finance['complete'])
            self.assertIsNone(finance['totals']['revenue'])
            self.assertIsNone(finance['totals']['profit'])
            # A change made outside the tracked workflows must not yield a fake storage cost.
            fixture.sql_batch(["UPDATE SC_Data.ProductInventory SET quantity=quantity+1 WHERE uid='" + second + "'"])
            status, finance = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/financials', token=token)
            self.assertEqual(status, 200, finance)
            self.assertIn('Shared stock changed outside the tracked run', finance['incompleteReasons'])
            self.assertIsNone(finance['totals']['storageCost'])
        finally:
            updates = ["UPDATE SC_Data.ProductInventory SET quantity=0,quantityReserved=0 WHERE productId='" + product + "'", "UPDATE SC_Data.TDAInventoryBlock SET Active=0 WHERE ID='" + block + "'"]
            if run_id:
                updates += ["UPDATE SC_Data.TDAOrderPackage SET Status='CANCELLED' WHERE RunID='" + run_id + "'", "UPDATE SC_Data.TDAWarehouseTask SET Status='CANCELLED' WHERE RunID='" + run_id + "'"]
            updates += ["UPDATE SC_Data.SalesOrder SET orderStatus='Cancelled' WHERE uid='" + order + "'" for order in orders]
            fixture.sql_batch(updates)
            if token:
                self.assertEqual(fixture.api.rest_request('POST', '/reservations/reconcile', {}, token)[0], 200)


if __name__ == '__main__':
    unittest.main()
