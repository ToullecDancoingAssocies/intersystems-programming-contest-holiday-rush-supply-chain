"""A multi-line order remains reserved until every package is picked up."""
from datetime import datetime, timedelta
from decimal import Decimal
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


class PartialHandoverTests(unittest.TestCase):
    def test_two_visits_complete_only_after_both_order_lines(self):
        suffix = uuid.uuid4().hex
        parent, product, bom, association, inventory = ('TDA-' + kind + '-' + suffix for kind in ('MULTI','MULTIPART','MULTIBOM','MULTIPS','MULTIINV'))
        loss_inventory, block = 'TDA-MULTILOSS-' + suffix, uuid.uuid4().hex
        fixture.sql_batch([
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + parent + "','Multi-line assortment test','EACH')",
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + product + "','Multi-line physical test','EACH')",
            "INSERT INTO SC_Data.TDAProductSalePrice (ProductID,UnitPrice,Currency,Source) VALUES ('" + parent + "',15,'USD','TEST')",
            "INSERT INTO SC_Data.TDAProductSalePrice (ProductID,UnitPrice,Currency,Source) VALUES ('" + product + "',30,'USD','TEST')",
            "INSERT INTO SC_Data.ProductSupplier (uid,productId,supplierId,unitPrice,currency,unitOfMeasure) VALUES ('" + association + "','" + product + "','ARSENAL',10,'USD','EACH')",
            "INSERT INTO SC_Data.TDAProductSupplierWeight (ProductSupplierID,UnitWeightKg,Source) VALUES ('" + association + "',1,'TEST')",
            "INSERT INTO SC_Data.BOM (uid,productId,itemId,quantity,unitOfMeasure,isAlternate) VALUES ('" + bom + "','" + parent + "','" + product + "',2,'EACH',0)",
            "INSERT INTO SC_Data.ProductInventory (uid,productId,siteLocationId,locationNumber,quantity,quantityUom,lotNumber,expirationDate,storageDate) VALUES ('" + inventory + "','" + product + "','LOC-WARE-001','A-003',10,'EACH','TEST',CAST('2035-01-01 00:00:00' AS TIMESTAMP),CAST('2026-01-01 00:00:00' AS TIMESTAMP))",
            "INSERT INTO SC_Data.TDAInventoryProvenance (InventoryID,ProductSupplierID,UnitWeightKg,UnitPrice,Currency,Source) VALUES ('" + inventory + "','" + association + "',1,10,'USD','TEST')",
            "INSERT INTO SC_Data.ProductInventory (uid,productId,siteLocationId,locationNumber,quantity,quantityUom,lotNumber,expirationDate,storageDate) VALUES ('" + loss_inventory + "','" + product + "','LOC-WARE-001','A-003',1,'EACH','LOSS',CAST('2020-01-01 00:00:00' AS TIMESTAMP),CAST('2019-01-01 00:00:00' AS TIMESTAMP))",
            "INSERT INTO SC_Data.TDAInventoryProvenance (InventoryID,ProductSupplierID,UnitWeightKg,UnitPrice,Currency,Source) VALUES ('" + loss_inventory + "','" + association + "',1,10,'USD','TEST')",
            "INSERT INTO SC_Data.TDAInventoryBlock (ID,InventoryID,BlockType,Active,Reason,ReadingID,ChangedAt) VALUES ('" + block + "','" + loss_inventory + "','EXPIRATION',1,'EXPIRED',NULL,CURRENT_TIMESTAMP)",
        ])
        token, run_id, order_id = None, None, None
        try:
            status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
            self.assertEqual(status, 200, login)
            token = login['access_token']
            status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-MULTI-' + suffix, 'durationSeconds': 20000, 'hourSeconds': 60}, token)
            self.assertEqual(status, 201, run)
            run_id = run['runId']
            # Later catalog edits must not change this game's selling prices.
            fixture.sql_batch(["UPDATE SC_Data.TDAProductSalePrice SET UnitPrice=99 WHERE ProductID='" + parent + "'"])
            status, config = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/settings', token=token)
            self.assertEqual(status, 200, config)
            config['configuration']['settings']['PICKUP_CAPACITY_KG']['value'] = '8'
            config['configuration']['settings']['PICKUP_TRIGGER_KG']['value'] = '8'
            snapshot = json.dumps(config['configuration'], separators=(',', ':')).replace("'", "''")
            fixture.sql_batch(["UPDATE SC_Data.TDAGameRun SET SettingsSnapshot='" + snapshot + "' WHERE ID='" + run_id + "'"])
            event = {'id': 'multi-' + suffix, 'type': 'customer_order', 'sendStep': 0, 'requestedDeliveryStep': 1, 'customerId': 'DAVOUT', 'lines': [{'productId': parent, 'quantity': 4}, {'productId': product, 'quantity': 2}]}
            status, order = fixture.api.rest_request('POST', '/game-runs/' + run_id + '/orders', {'event': event}, token)
            self.assertEqual(status, 201, order)
            order_id = order['orderId']
            self.assertEqual(fixture.api.rest_request('POST', '/game-runs/' + run_id + '/orders/' + order_id + '/pickup', {}, token)[0], 200)
            prep = '/game-runs/' + run_id + '/preparations/process'
            for _ in range(2):
                status, result = fixture.api.rest_request('POST', prep, {}, token)
                self.assertEqual(status, 200, result)
                self.assertEqual(result['stage'], 'PREPARING')
            self.assertEqual(fixture.api.rest_request('POST', prep, {}, token)[1]['processed'], 0)
            status, roster = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/employees', token=token)
            self.assertEqual(status, 200, roster)
            origin = datetime.fromisoformat(run['simulatedStart'])
            monday = (origin + timedelta(days=(7-origin.weekday()) % 7 or 7)).date()
            day, statements = origin.date() - timedelta(days=2), []
            while day <= monday:
                if day.weekday() < 5:
                    for employee in roster['employees']:
                        at = day.isoformat() + (' 06:00:00' if employee['team'] == 1 else ' 14:00:00')
                        statements.append("INSERT INTO SC_Data.TDAAttendance (ID,RunID,EmployeeID,WorkDate,Status,OvertimeHistory,StartedAt,DecidedAt) VALUES ('" + uuid.uuid4().hex + "','" + run_id + "','" + employee['id'] + "',CAST('" + day.isoformat() + "' AS DATE),'PRESENT',0,CAST('" + at + "' AS TIMESTAMP),CAST('" + at + "' AS TIMESTAMP))")
                day += timedelta(days=1)
            fixture.sql_batch(statements)
            attendance_test.move_clock(run, datetime.combine(monday, datetime.min.time()).replace(hour=10))
            status, loss = fixture.api.rest_request('POST', '/inventory/' + loss_inventory + '/expiration-loss', {'requestId': 'multi-loss-' + suffix, 'runId': run_id, 'asOf': monday.isoformat(), 'quantity': 1}, token)
            self.assertEqual(status, 201, loss)
            self.assertEqual(fixture.api.rest_request('POST', '/game-runs/' + run_id + '/warehouse-tasks/tick', {}, token)[0], 200)
            status, ready = fixture.api.rest_request('POST', prep, {}, token)
            self.assertEqual(status, 200, ready)
            self.assertEqual((ready['stage'], ready['processed']), ('READY', 2))
            carrier = '/game-runs/' + run_id + '/carrier-requests'
            for attempt in (1, 2):
                request = {'requestId': 'multi-' + str(attempt) + '-' + suffix, 'carrierId': 'CAR001', 'trigger': 'AUTOMATIC', 'visitType': 'STANDARD'}
                self.assertEqual(fixture.api.rest_request('POST', carrier, request, token)[0], 201)
                status, sent = fixture.api.rest_request('POST', carrier + '/dispatch-due', {}, token)
                self.assertEqual(status, 200, sent)
                status, details = fixture.api.rest_request('GET', '/game-runs/' + run_id, token=token)
                self.assertEqual(status, 200, details)
                fixture.sql_batch(["UPDATE SC_Data.TDASimulationEvent SET ScheduledAt=CAST('" + details['simulatedNow'] + "' AS TIMESTAMP) WHERE ID='" + sent['visitEventId'] + "'"])
                self.assertEqual(fixture.api.rest_request('POST', carrier + '/process-arrivals', {}, token)[1]['processed'], 1)
                attendance_test.move_clock(run, datetime.combine(monday, datetime.min.time()).replace(hour=10 + attempt))
                self.assertEqual(fixture.api.rest_request('POST', '/game-runs/' + run_id + '/warehouse-tasks/tick', {}, token)[0], 200)
                status, delivery = fixture.api.rest_request('POST', carrier + '/process-handovers', {}, token)
                self.assertEqual(status, 200, delivery)
                self.assertEqual((delivery['processed'], len(delivery['collectedPackages'])), (1, 1))
                self.assertEqual(delivery['collectedPackages'][0]['orderComplete'], attempt == 2)
                shipment_id = delivery['collectedPackages'][0]['shipmentId']
                self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.SalesShipmentLine WHERE salesShipmentId='" + shipment_id + "' AND value=60 AND valueCurrency='USD'"), 1)
                if attempt == 1:
                    self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.SalesOrder WHERE uid='" + order_id + "' AND orderStatus='PartialShip'"), 1)
                    self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAGameOrder WHERE ID='" + order_id + "' AND PickupEpoch IS NULL"), 1)
                    self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.ProductInventory WHERE uid='" + inventory + "' AND quantity=quantityReserved AND quantity>0"), 1)
                else:
                    self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.SalesOrder WHERE uid='" + order_id + "' AND orderStatus='Delivered'"), 1)
                    self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.ProductInventory WHERE uid='" + inventory + "' AND quantity=0 AND quantityReserved=0"), 1)
                    self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAGameOrder WHERE ID='" + order_id + "' AND PickupBy='SIM-CARRIER'"), 1)
            status, finance = fixture.api.rest_request('GET', '/game-runs/' + run_id + '/financials', token=token)
            self.assertEqual(status, 200, finance)
            self.assertTrue(finance['complete'], finance)
            self.assertEqual(finance['totals']['revenue'], '120.00')
            self.assertEqual(finance['totals']['goodsSoldCost'], '100.00')
            self.assertEqual(finance['totals']['carrierCost'], '100.00')
            self.assertEqual(finance['totals']['lossCost'], '10.00')
            self.assertEqual(len(finance['packages']), 2)
            self.assertEqual(sum(Decimal(item['allocatedCarrierCost']) for item in finance['packages']), Decimal('100.00'))
            self.assertEqual(sum(Decimal(item['allocatedLossCost']) for item in finance['packages']), Decimal('10.00'))
            self.assertEqual(sorted(Decimal(item['allocatedLossCost']) for item in finance['packages']), [Decimal('2.00'), Decimal('8.00')])
            self.assertTrue(all(item['allocatedWeeklyLaborCost'] is not None and item['allocatedProfit'] is not None for item in finance['packages']))
            self.assertIsNotNone(finance['totals']['profit'])
            self.assertEqual(sum(Decimal(item['allocatedRevenue']) for item in finance['employees']), Decimal('120.00'))
            self.assertEqual(sum(Decimal(item['allocatedProfit']) for item in finance['employees']), Decimal(finance['totals']['profit']))
        finally:
            statements = ["UPDATE SC_Data.ProductInventory SET quantity=0,quantityReserved=0 WHERE uid IN ('" + inventory + "','" + loss_inventory + "')", "UPDATE SC_Data.TDAInventoryBlock SET Active=0 WHERE ID='" + block + "'"]
            if run_id:
                statements += ["UPDATE SC_Data.TDAOrderPackage SET Status='CANCELLED' WHERE RunID='" + run_id + "'", "UPDATE SC_Data.TDAWarehouseTask SET Status='CANCELLED' WHERE RunID='" + run_id + "'"]
            if order_id:
                statements.append("UPDATE SC_Data.SalesOrder SET orderStatus='Cancelled' WHERE uid='" + order_id + "'")
            fixture.sql_batch(statements)
            if token:
                self.assertEqual(fixture.api.rest_request('POST', '/reservations/reconcile', {}, token)[0], 200)


if __name__ == '__main__':
    unittest.main()
