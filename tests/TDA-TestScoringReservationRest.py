"""A scoring-only pickup must not release physical order reservations."""
import importlib.util
import os
from pathlib import Path
import unittest
import uuid

spec = importlib.util.spec_from_file_location('env_fixture', Path(__file__).with_name('TDA-TestEnvironmentRest.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class ScoringReservationTests(unittest.TestCase):
    def test_scoring_pickup_keeps_reserved_quantity(self):
        suffix = uuid.uuid4().hex
        product = 'TDA-SCORE-' + suffix
        inventory = 'TDA-SCORE-INV-' + suffix
        fixture.sql_batch([
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + product + "','Scoring reservation test','EACH')",
            "INSERT INTO SC_Data.ProductInventory (uid,productId,siteLocationId,locationNumber,quantity,quantityUom,lotNumber,expirationDate) VALUES ('" + inventory + "','" + product + "','LOC-WARE-001','A-003',7,'EACH','TEST',CAST('2035-01-01 00:00:00' AS TIMESTAMP))",
        ])
        order_id = None
        token = None
        try:
            status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
            self.assertEqual(status, 200, login)
            token = login['access_token']
            status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-SCORE-' + suffix, 'durationSeconds': 600, 'hourSeconds': 60}, token)
            self.assertEqual(status, 201, run)
            event = {'id': 'order-' + suffix, 'type': 'customer_order', 'sendStep': 0, 'requestedDeliveryStep': 1,
                     'customerId': 'DAVOUT', 'lines': [{'productId': product, 'quantity': 4}]}
            status, order = fixture.api.rest_request('POST', '/game-runs/' + run['runId'] + '/orders', {'event': event}, token)
            self.assertEqual(status, 201, order)
            order_id = order['orderId']
            status, result = fixture.api.rest_request('POST', '/game-runs/' + run['runId'] + '/orders/' + order_id + '/pickup', {}, token)
            self.assertEqual(status, 200, result)
            status, result = fixture.api.rest_request('POST', '/reservations/reconcile', {}, token)
            self.assertEqual(status, 200, result)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.ProductInventory WHERE uid='" + inventory + "' AND quantity=7 AND quantityReserved=4"), 1)
        finally:
            updates = ["UPDATE SC_Data.ProductInventory SET quantity=0,quantityReserved=0 WHERE uid='" + inventory + "'"]
            if order_id:
                updates.append("UPDATE SC_Data.SalesOrder SET orderStatus='Cancelled' WHERE uid='" + order_id + "'")
            fixture.sql_batch(updates)
            if token:
                status, result = fixture.api.rest_request('POST', '/reservations/reconcile', {}, token)
                self.assertEqual(status, 200, result)


if __name__ == '__main__':
    unittest.main()
