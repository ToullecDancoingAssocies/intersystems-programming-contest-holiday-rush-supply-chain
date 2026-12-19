"""Verify A+B sold demand and shortage alerts with isolated physical stock."""
import importlib.util
import os
from pathlib import Path
import unittest
import uuid

spec = importlib.util.spec_from_file_location('fixture', Path(__file__).with_name('TDA-TestEnvironmentRest.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class StockShortageTests(unittest.TestCase):
    def test_six_physical_ten_sold_and_other_areas_excluded(self):
        suffix = uuid.uuid4().hex
        product = 'TDA-SHORT-' + suffix
        ids = ['TDA-SHORT-' + part + '-' + suffix for part in ('A', 'B', 'S', 'U')]
        fixture.sql_batch([
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + product + "','Shortage test','EACH')",
            *["INSERT INTO SC_Data.ProductInventory (uid,productId,siteLocationId,locationNumber,quantity,quantityUom,lotNumber,expirationDate) VALUES ('" + iid + "','" + product + "','LOC-WARE-001'," + ("NULL" if cell is None else "'" + cell + "'") + "," + str(quantity) + ",'EACH','TEST',CAST('2035-01-01 00:00:00' AS TIMESTAMP))"
              for iid, cell, quantity in zip(ids, ('A-003', 'B-003', 'SAMPLE-003', None), (2, 4, 100, 100))],
        ])
        token = None
        order_id = None
        try:
            status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
            self.assertEqual(status, 200, login)
            token = login['access_token']
            status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-SHORT-' + suffix, 'durationSeconds': 600, 'hourSeconds': 60}, token)
            self.assertEqual(status, 201, run)
            event = {'id': 'short-' + suffix, 'type': 'customer_order', 'sendStep': 0, 'requestedDeliveryStep': 1,
                     'customerId': 'DAVOUT', 'lines': [{'productId': product, 'quantity': 10}]}
            status, order = fixture.api.rest_request('POST', '/game-runs/' + run['runId'] + '/orders', {'event': event}, token)
            self.assertEqual(status, 201, order)
            order_id = order['orderId']
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.ProductInventory WHERE productId='" + product + "' AND quantityReserved=10"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAAlert WHERE ProductID='" + product + "' AND AlertType='STOCK_SHORTAGE' AND CommunicatedAt IS NULL"), 1)
            status, alerts = fixture.api.rest_request('GET', '/alerts?type=STOCK_SHORTAGE&productId=' + product, token=token)
            self.assertEqual(status, 200, alerts)
            self.assertEqual(len(alerts['alerts']), 1)
            self.assertIn('balance=-4', alerts['alerts'][0]['message'])
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAAlert WHERE ProductID='" + product + "' AND AlertType='STOCK_SHORTAGE' AND CommunicatedAt IS NOT NULL"), 1)
        finally:
            updates = ["UPDATE SC_Data.ProductInventory SET locationNumber=NULL,quantity=0,quantityReserved=0 WHERE uid IN ('" + "','".join(ids) + "')"]
            if order_id:
                updates.append("UPDATE SC_Data.SalesOrder SET orderStatus='Cancelled' WHERE uid='" + order_id + "'")
            fixture.sql_batch(updates)
            if token:
                fixture.api.rest_request('GET', '/alerts?productId=' + product, token=token)
                fixture.api.rest_request('POST', '/reservations/reconcile', {}, token)


if __name__ == '__main__':
    unittest.main()
