"""Schedule an isolated SCO supplier order and verify idempotence in real IRIS."""
from datetime import datetime, timedelta
import importlib.util
import os
from pathlib import Path
import time
import unittest
import uuid

spec = importlib.util.spec_from_file_location('fixture', Path(__file__).with_name('TDA-TestEnvironmentRest.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class SupplierOrdersRestTests(unittest.TestCase):
    def test_due_order_is_sent_to_the_separate_simulator(self):
        status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-SUPPLY-DISPATCH-' + uuid.uuid4().hex, 'durationSeconds': 120, 'hourSeconds': 1}, token)
        self.assertEqual(status, 201, run)
        scheduled = (datetime.fromisoformat(run['simulatedStart']) + timedelta(hours=2)).strftime('%Y-%m-%d %H:%M:%S')
        payload = {'requestId': 'dispatch-' + uuid.uuid4().hex, 'productId': 'PART-AID', 'supplierId': 'ARSENAL',
                   'unit': 'EACH', 'quantity': 3, 'scheduledAt': scheduled}
        base = '/game-runs/' + run['runId'] + '/supplier-orders'
        status, created = fixture.api.rest_request('POST', base, payload, token)
        self.assertEqual(status, 201, created)
        order_id, event_id = created['orderId'], created['eventId']
        delivery_id = shipment_id = waiting_id = task_id = None
        try:
            time.sleep(2.2)
            status, result = fixture.api.rest_request('POST', base + '/dispatch-due', {}, token)
            self.assertEqual(status, 200, result)
            self.assertEqual(result['processed'], 1)
            delivery_id = result['deliveryEventId']
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.PurchaseOrder WHERE uid='" + order_id + "' AND orderStatus='Open' AND orderPlacedDate IS NOT NULL"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDASimulationEvent WHERE ID='" + event_id + "' AND Status='COMPLETED'"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDASimulationEvent WHERE ID='" + delivery_id + "' AND EventType='SUPPLIER_DELIVERY' AND Status='PENDING'"), 1)
            status, again = fixture.api.rest_request('POST', base + '/dispatch-due', {}, token)
            self.assertEqual(status, 200, again)
            self.assertEqual(again['processed'], 0)
            # Move only this fixture's arrival forward to exercise the due event.
            fixture.sql_batch(["UPDATE SC_Data.TDASimulationEvent SET ScheduledAt=CAST('" + run['simulatedStart'] + "' AS TIMESTAMP) WHERE ID='" + delivery_id + "'"])
            status, arrival = fixture.api.rest_request('POST', base + '/process-arrivals', {}, token)
            self.assertEqual(status, 200, arrival)
            self.assertEqual(arrival['processed'], 1)
            self.assertFalse(arrival['stockChanged'])
            shipment_id, waiting_id, task_id = arrival['shipmentId'], arrival['waitingEventId'], arrival['workTaskId']
            self.assertIsNotNone(task_id)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAWarehouseTask WHERE ID='" + task_id + "' AND SourceID='" + waiting_id + "' AND TaskType='RECEIVING' AND WeightKg>0"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.SupplyShipment WHERE uid='" + shipment_id + "' AND supplierId='ARSENAL' AND status='Arrived'"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.SupplyShipmentLine WHERE supplyShipmentId='" + shipment_id + "' AND purchaseOrderId='" + order_id + "' AND productId='PART-AID' AND quantityShipped=3"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDASimulationEvent WHERE ID='" + waiting_id + "' AND EventType='RECEIVING_WAIT' AND Status='PENDING'"), 1)
            shipment_line = shipment_id + '-1'
            receipt_body = {'requestId': 'receipt-' + uuid.uuid4().hex, 'supplierId': 'ARSENAL', 'shipmentId': shipment_id,
                            'lines': [{'shipmentLineId': shipment_line, 'productId': 'PART-AID', 'unit': 'EACH',
                                       'expected': 1, 'counted': 1, 'accepted': 1, 'rejected': 0, 'condition': 'GOOD'}]}
            before = fixture.sql_count("SELECT COALESCE(SUM(quantity),0) FROM SC_Data.ProductInventory WHERE productId='PART-AID'")
            status, receipt = fixture.api.rest_request('POST', '/receipts', receipt_body, token)
            self.assertEqual(status, 201, receipt)
            self.assertFalse(receipt['availableForStock'])
            status, duplicate = fixture.api.rest_request('POST', '/receipts', receipt_body, token)
            self.assertEqual(status, 200, duplicate)
            self.assertTrue(duplicate['duplicate'])
            self.assertEqual(duplicate['receiptId'], receipt['receiptId'])
            changed = dict(receipt_body, lines=[dict(receipt_body['lines'][0], lotNumber='DIFFERENT')])
            self.assertEqual(fixture.api.rest_request('POST', '/receipts', changed, token)[0], 409)
            another = dict(receipt_body, requestId='another-' + uuid.uuid4().hex, lines=[dict(receipt_body['lines'][0], expected=3, counted=3, accepted=3)])
            self.assertEqual(fixture.api.rest_request('POST', '/receipts', another, token)[0], 409)
            remaining = dict(receipt_body, requestId='remaining-' + uuid.uuid4().hex, lines=[dict(receipt_body['lines'][0], expected=2, counted=2, accepted=2)])
            status, second = fixture.api.rest_request('POST', '/receipts', remaining, token)
            self.assertEqual(status, 201, second)
            self.assertEqual(fixture.api.rest_request('POST', '/receipts', remaining, token)[0], 200)
            fixture.sql_batch(["UPDATE SC_Data.TDAWarehouseTask SET Status='WORK_DONE',ProgressFine=WeightKg,CompletedKg=WeightKg WHERE ID='" + task_id + "'"])
            status, review = fixture.api.rest_request('POST', '/game-runs/' + run['runId'] + '/receiving/process', {}, token)
            self.assertEqual(status, 200, review)
            self.assertEqual(review['stage'], 'REVIEW')
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAAlert WHERE AlertType='RECEIVING_REVIEW' AND Message LIKE '%" + waiting_id + "%'"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAGoodsReceiptLine WHERE ReceiptID='" + receipt['receiptId'] + "' AND ShipmentLineID='" + shipment_line + "'"), 1)
            self.assertEqual(fixture.sql_count("SELECT COALESCE(SUM(quantity),0) FROM SC_Data.ProductInventory WHERE productId='PART-AID'"), before)
            bad = dict(receipt_body, lines=[dict(receipt_body['lines'][0], productId='PART-FIR')])
            self.assertEqual(fixture.api.rest_request('POST', '/receipts', bad, token)[0], 400)
            status, again = fixture.api.rest_request('POST', base + '/process-arrivals', {}, token)
            self.assertEqual(status, 200, again)
            self.assertEqual(again['processed'], 0)
        finally:
            updates = ["UPDATE SC_Data.PurchaseOrder SET orderStatus='Cancelled' WHERE uid='" + order_id + "'",
                       "UPDATE SC_Data.TDASimulationEvent SET Status='CANCELLED' WHERE ID='" + event_id + "'"]
            if delivery_id:
                updates.append("UPDATE SC_Data.TDASimulationEvent SET Status='CANCELLED' WHERE ID='" + delivery_id + "'")
            if waiting_id:
                updates.append("UPDATE SC_Data.TDASimulationEvent SET Status='CANCELLED' WHERE ID='" + waiting_id + "'")
            if task_id:
                updates.append("UPDATE SC_Data.TDAWarehouseTask SET Status='CANCELLED' WHERE ID='" + task_id + "'")
            if shipment_id:
                updates.append("UPDATE SC_Data.SupplyShipment SET status='Cancelled' WHERE uid='" + shipment_id + "'")
            fixture.sql_batch(updates)

    def test_game_freezes_supplier_price_and_weight(self):
        status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        suffix = uuid.uuid4().hex
        product, association = 'TDA-REF-' + suffix, 'TDA-PS-' + suffix
        fixture.sql_batch([
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + product + "','Supplier snapshot test','EACH')",
            "INSERT INTO SC_Data.ProductSupplier (uid,productId,supplierId,unitPrice,currency,unitOfMeasure) VALUES ('" + association + "','" + product + "','ARSENAL',15,'USD','EACH')",
            "INSERT INTO SC_Data.TDAProductSupplierWeight (ProductSupplierID,UnitWeightKg,Source) VALUES ('" + association + "',1.234,'TEST')",
        ])
        status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-REF-' + suffix, 'durationSeconds': 600, 'hourSeconds': 60}, token)
        self.assertEqual(status, 201, run)
        fixture.sql_batch(["UPDATE SC_Data.ProductSupplier SET unitPrice=99 WHERE uid='" + association + "'",
                           "UPDATE SC_Data.TDAProductSupplierWeight SET UnitWeightKg=4 WHERE ProductSupplierID='" + association + "'"])
        scheduled = (datetime.fromisoformat(run['simulatedStart']) + timedelta(hours=2)).strftime('%Y-%m-%d %H:%M:%S')
        body = {'requestId': 'snapshot-' + suffix, 'productId': product, 'supplierId': 'ARSENAL', 'unit': 'EACH', 'quantity': 1, 'scheduledAt': scheduled}
        status, order = fixture.api.rest_request('POST', '/game-runs/' + run['runId'] + '/supplier-orders', body, token)
        self.assertEqual(status, 201, order)
        self.assertTrue(order['priceKnown'])
        self.assertTrue(order['weightKnown'])
        self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDASimulationEvent WHERE ID='" + order['eventId'] + "' AND Payload LIKE '%\"unitPrice\":\"15%' AND Payload LIKE '%\"unitWeightKg\":\"1.234\"%'"), 1)
        fixture.sql_batch(["UPDATE SC_Data.PurchaseOrder SET orderStatus='Cancelled' WHERE uid='" + order['orderId'] + "'", "UPDATE SC_Data.TDASimulationEvent SET Status='CANCELLED' WHERE ID='" + order['eventId'] + "'"])

    def test_schedule_is_distinct_from_dispatch_and_is_idempotent(self):
        status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-SUPPLY-' + uuid.uuid4().hex, 'durationSeconds': 600, 'hourSeconds': 60}, token)
        self.assertEqual(status, 201, run)
        scheduled = (datetime.fromisoformat(run['simulatedStart']) + timedelta(hours=2)).strftime('%Y-%m-%d %H:%M:%S')
        payload = {'requestId': 'test-' + uuid.uuid4().hex, 'productId': 'PART-AID', 'supplierId': 'ARSENAL',
                   'unit': 'EACH', 'quantity': 3, 'scheduledAt': scheduled}
        path = '/game-runs/' + run['runId'] + '/supplier-orders'
        order_id = event_id = None
        try:
            status, result = fixture.api.rest_request('POST', path, payload, token)
            self.assertEqual(status, 201, result)
            order_id, event_id = result['orderId'], result['eventId']
            self.assertFalse(result['supplierContacted'])
            self.assertTrue(result['priceKnown'])
            self.assertTrue(result['weightKnown'])
            status, repeated = fixture.api.rest_request('POST', path, payload, token)
            self.assertEqual(status, 200, repeated)
            self.assertTrue(repeated['duplicate'])
            self.assertEqual(repeated['orderId'], order_id)
            different = dict(payload, quantity=4)
            self.assertEqual(fixture.api.rest_request('POST', path, different, token)[0], 409)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.PurchaseOrder WHERE uid='" + order_id + "' AND supplierId='ARSENAL' AND orderStatus='Draft' AND orderPlacedDate IS NULL"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.PurchaseOrderLine WHERE purchaseOrderId='" + order_id + "' AND productId='PART-AID' AND quantity=3"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDASimulationEvent WHERE ID='" + event_id + "' AND Status='PENDING' AND EventType='SUPPLIER_ORDER'"), 1)
            self.assertEqual(fixture.api.rest_request('POST', path, dict(payload, requestId='bad-' + uuid.uuid4().hex, productId='UNKNOWN'), token)[0], 400)
        finally:
            updates = []
            if order_id:
                updates.append("UPDATE SC_Data.PurchaseOrder SET orderStatus='Cancelled' WHERE uid='" + order_id + "'")
            if event_id:
                updates.append("UPDATE SC_Data.TDASimulationEvent SET Status='CANCELLED' WHERE ID='" + event_id + "'")
            if updates:
                fixture.sql_batch(updates)


if __name__ == '__main__':
    unittest.main()
