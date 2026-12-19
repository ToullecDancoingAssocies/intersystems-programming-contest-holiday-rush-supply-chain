"""A game order keeps its physical BOM requirements after reference changes."""
import importlib.util
import os
from pathlib import Path
import unittest
import uuid

spec = importlib.util.spec_from_file_location('fixture', Path(__file__).with_name('TDA-TestEnvironmentRest.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class FrozenOrderComponentsTests(unittest.TestCase):
    def test_bom_changes_do_not_rewrite_sold_components(self):
        suffix = uuid.uuid4().hex
        parent, component, inventory, bom = ('TDA-' + kind + '-' + suffix for kind in ('PARENT','PART','INV','BOM'))
        fixture.sql_batch([
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + parent + "','Assortment snapshot test','EACH')",
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + component + "','Component snapshot test','EACH')",
            "INSERT INTO SC_Data.BOM (uid,productId,itemId,quantity,unitOfMeasure,isAlternate) VALUES ('" + bom + "','" + parent + "','" + component + "',2,'EACH',0)",
            "INSERT INTO SC_Data.ProductInventory (uid,productId,siteLocationId,locationNumber,quantity,quantityUom,lotNumber,expirationDate,storageDate) VALUES ('" + inventory + "','" + component + "','LOC-WARE-001','A-003',20,'EACH','TEST',CAST('2035-01-01 00:00:00' AS TIMESTAMP),CAST('2026-01-01 00:00:00' AS TIMESTAMP))",
        ])
        token, order_id = None, None
        try:
            status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
            self.assertEqual(status, 200, login)
            token = login['access_token']
            status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-BOM-' + suffix, 'durationSeconds': 600, 'hourSeconds': 60}, token)
            self.assertEqual(status, 201, run)
            event = {'id': 'bom-' + suffix, 'type': 'customer_order', 'sendStep': 0, 'requestedDeliveryStep': 1, 'customerId': 'DAVOUT', 'lines': [{'productId': parent, 'quantity': 2}]}
            status, order = fixture.api.rest_request('POST', '/game-runs/' + run['runId'] + '/orders', {'event': event}, token)
            self.assertEqual(status, 201, order)
            order_id = order['orderId']
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.ProductInventory WHERE uid='" + inventory + "' AND quantityReserved=4"), 1)
            fixture.sql_batch(["UPDATE SC_Data.BOM SET quantity=7 WHERE uid='" + bom + "'"])
            status, result = fixture.api.rest_request('POST', '/reservations/reconcile', {}, token)
            self.assertEqual(status, 200, result)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.ProductInventory WHERE uid='" + inventory + "' AND quantityReserved=4"), 1)
            snapshot_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-order-components:' + order_id + '-1').hex
            try:
                fixture.sql_batch(["UPDATE SC_Data.TDASimulationEvent SET Status='TEST_MISSING' WHERE ID='" + snapshot_id + "'"])
                self.assertGreaterEqual(fixture.api.rest_request('POST', '/reservations/reconcile', {}, token)[0], 400)
            finally:
                fixture.sql_batch(["UPDATE SC_Data.TDASimulationEvent SET Status='SNAPSHOT' WHERE ID='" + snapshot_id + "'"])
            self.assertEqual(fixture.api.rest_request('POST', '/reservations/reconcile', {}, token)[0], 200)
        finally:
            updates = ["UPDATE SC_Data.ProductInventory SET quantity=0,quantityReserved=0 WHERE uid='" + inventory + "'"]
            if order_id:
                updates.append("UPDATE SC_Data.SalesOrder SET orderStatus='Cancelled' WHERE uid='" + order_id + "'")
            fixture.sql_batch(updates)
            if token:
                self.assertEqual(fixture.api.rest_request('POST', '/reservations/reconcile', {}, token)[0], 200)


if __name__ == '__main__':
    unittest.main()
