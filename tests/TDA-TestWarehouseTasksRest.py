"""Verify work-request persistence without pretending that work was performed."""
import importlib.util
import os
from pathlib import Path
import unittest
import uuid

spec = importlib.util.spec_from_file_location('fixture', Path(__file__).with_name('TDA-TestEnvironmentRest.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class WarehouseTasksRestTests(unittest.TestCase):
    def test_waiting_task_is_linked_and_idempotent(self):
        suffix = uuid.uuid4().hex
        product = 'TDA-TASK-' + suffix
        fixture.sql_batch(["INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + product + "','Task queue test','EACH')"])
        status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-TASK-' + suffix, 'durationSeconds': 600, 'hourSeconds': 60}, token)
        self.assertEqual(status, 201, run)
        order_id = task_id = None
        try:
            event = {'id': 'order-' + suffix, 'type': 'customer_order', 'sendStep': 0, 'requestedDeliveryStep': 1,
                     'customerId': 'DAVOUT', 'lines': [{'productId': product, 'quantity': 1}]}
            status, order = fixture.api.rest_request('POST', '/game-runs/' + run['runId'] + '/orders', {'event': event}, token)
            self.assertEqual(status, 201, order)
            order_id = order['orderId']
            path = '/game-runs/' + run['runId'] + '/warehouse-tasks'
            payload = {'requestId': 'task-' + suffix, 'type': 'PREPARATION', 'sourceId': order_id, 'weightKg': 10}
            status, task = fixture.api.rest_request('POST', path, payload, token)
            self.assertEqual(status, 201, task)
            task_id = task['taskId']
            self.assertEqual(task['status'], 'WAITING')
            self.assertFalse(task['workStarted'])
            status, repeat = fixture.api.rest_request('POST', path, payload, token)
            self.assertEqual(status, 200, repeat)
            self.assertTrue(repeat['duplicate'])
            self.assertEqual(fixture.api.rest_request('POST', path, dict(payload, weightKg=11), token)[0], 409)
            self.assertEqual(fixture.api.rest_request('POST', path, dict(payload, requestId='other-' + suffix), token)[0], 409)
            status, listing = fixture.api.rest_request('GET', path, token=token)
            self.assertEqual(status, 200, listing)
            self.assertEqual(len(listing['tasks']), 1)
            self.assertEqual(float(listing['tasks'][0]['completedKg']), 0)
            status, tick = fixture.api.rest_request('POST', path + '/tick', {}, token)
            self.assertEqual(status, 200, tick)
            self.assertFalse(tick['workIsPhysicalCompletion'])
            self.assertEqual(tick['completedTasks'], [])
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAWarehouseTask WHERE ID='" + task_id + "' AND SourceID='" + order_id + "' AND Status='WAITING' AND CompletedKg=0"), 1)
        finally:
            updates = ["UPDATE SC_Data.ProductInventory SET quantity=0,quantityReserved=0 WHERE productId='" + product + "'"]
            if order_id:
                updates.append("UPDATE SC_Data.SalesOrder SET orderStatus='Cancelled' WHERE uid='" + order_id + "'")
            if task_id:
                updates.append("UPDATE SC_Data.TDAWarehouseTask SET Status='CANCELLED' WHERE ID='" + task_id + "'")
            fixture.sql_batch(updates)
            fixture.api.rest_request('GET', '/alerts?productId=' + product, token=token)
            fixture.api.rest_request('POST', '/reservations/reconcile', {}, token)


if __name__ == '__main__':
    unittest.main()
