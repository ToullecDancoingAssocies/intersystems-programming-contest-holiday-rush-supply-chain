"""Exercise the next-lot endpoint against isolated real SCO inventory rows."""
import importlib.util
import os
from pathlib import Path
import unittest
import uuid

base = Path(__file__).parent
spec = importlib.util.spec_from_file_location('csv_rest', base / 'TDA-TestCsvImportation.py')
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)
fixture_spec = importlib.util.spec_from_file_location('environment_test_helpers', base / 'TDA-TestEnvironmentRest.py')
helpers = importlib.util.module_from_spec(fixture_spec)
fixture_spec.loader.exec_module(helpers)


class NextLotTests(unittest.TestCase):
    def test_preparation_can_find_globally_reserved_goods(self):
        suffix = uuid.uuid4().hex
        product = 'TDA-PREP-' + suffix
        inventory = 'TDA-PREP-INV-' + suffix
        helpers.sql_batch([
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + product + "','Reserved preparation test','EACH')",
            "INSERT INTO SC_Data.StockReservation (uid,salesOrderId,salesOrderLineId,productId,locationId,quantity,unitOfMeasureId,reservedAt,status) SELECT '" + suffix + "','LEGACY','LEGACY','" + product + "','LOC-WARE-001',99,ID,CURRENT_TIMESTAMP,'Open' FROM SC_Data.UnitOfMeasure WHERE Code='EACH'",
            "INSERT INTO SC_Data.ProductInventory (uid,productId,siteLocationId,locationNumber,quantity,quantityReserved,quantityUom,lotNumber,expirationDate) VALUES ('" + inventory + "','" + product + "','LOC-WARE-001','A-003',5,10,'EACH','TEST',CAST('2030-01-01 00:00:00' AS TIMESTAMP))",
        ])
        self.addCleanup(helpers.sql_batch, ["UPDATE SC_Data.ProductInventory SET locationNumber=NULL,quantity=0,quantityReserved=0 WHERE uid='" + inventory + "'"])
        self.addCleanup(helpers.sql_batch, ["DELETE FROM SC_Data.StockReservation WHERE uid='" + suffix + "'"])
        self.assertEqual(helpers.sql_count("SELECT COUNT(*) FROM SC_Data.StockReservation WHERE uid='" + suffix + "'"), 1)
        status, login = api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        url = '/next-expiring-lot/' + product + '/2029-01-01'
        self.assertEqual(api.rest_request('GET', url, token=token)[0], 404)
        status, result = api.rest_request('GET', url + '?purpose=preparation', token=token)
        self.assertEqual(status, 200, result)
        self.assertEqual(result['inventoryId'], inventory)
        self.assertEqual(result['availableQuantity'], 5)
        self.assertEqual(api.rest_request('GET', url + '?purpose=unknown', token=token)[0], 400)
        helpers.sql_batch(["UPDATE SC_Data.ProductInventory SET locationNumber=NULL WHERE uid='" + inventory + "'"])
        self.assertEqual(api.rest_request('GET', url + '?purpose=preparation', token=token)[0], 404)
        self.assertEqual(api.rest_request('GET', url, token=token)[0], 404)

    def test_equal_expiration_uses_earliest_storage_date(self):
        suffix = uuid.uuid4().hex
        product = 'TDA-FEFO-' + suffix
        later = 'TDA-FEFO-A-' + suffix
        earlier = 'TDA-FEFO-Z-' + suffix
        helpers.sql_batch([
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + product + "','FEFO tie test','EACH')",
            *["INSERT INTO SC_Data.ProductInventory (uid,productId,siteLocationId,locationNumber,quantity,quantityUom,lotNumber,expirationDate,storageDate) VALUES ('" + uid + "','" + product + "','LOC-WARE-001','A-003',5,'EACH','TEST',CAST('2030-01-01 00:00:00' AS TIMESTAMP),CAST('" + stored + " 00:00:00' AS TIMESTAMP))"
              for uid, stored in ((later, '2026-02-01'), (earlier, '2026-01-01'))],
        ])
        self.addCleanup(helpers.sql_batch, ["UPDATE SC_Data.ProductInventory SET locationNumber=NULL,quantity=0 WHERE uid IN ('" + later + "','" + earlier + "')"])
        status, login = api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        status, result = api.rest_request('GET', '/next-expiring-lot/' + product + '/2029-01-01', token=token)
        self.assertEqual(status, 200, result)
        self.assertEqual(result['inventoryId'], earlier)
        helpers.sql_batch(["UPDATE SC_Data.ProductInventory SET storageDate=NULL WHERE uid='" + earlier + "'"])
        status, result = api.rest_request('GET', '/next-expiring-lot/' + product + '/2029-01-01', token=token)
        self.assertEqual(status, 409, result)

    def test_expiration_day_is_eligible(self):
        suffix = uuid.uuid4().hex
        product = 'TDA-LOT-TEST-' + suffix
        first = 'TDA-LOT-A-' + suffix
        second = 'TDA-LOT-B-' + suffix
        helpers.sql_batch([
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + product + "','Next lot test product','EACH')",
            *["INSERT INTO SC_Data.ProductInventory (uid,productId,siteLocationId,locationNumber,quantity,quantityUom,lotNumber,expirationDate) VALUES ('" + uid + "','" + product + "','LOC-WARE-001','A-003',5,'EACH','TEST',CAST('" + expiry + " 00:00:00' AS TIMESTAMP))"
              for uid, expiry in ((first, '2030-01-01'), (second, '2030-01-02'))],
        ])
        self.addCleanup(helpers.sql_batch, ["UPDATE SC_Data.ProductInventory SET locationNumber=NULL,quantity=0 WHERE uid IN ('" + first + "','" + second + "')"])
        status, login = api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        status, item = api.rest_request('GET', '/next-expiring-lot/' + product + '/2030-01-01', token=token)
        self.assertEqual(status, 200, item)
        self.assertEqual(item['inventoryId'], first)
        status, item = api.rest_request('GET', '/next-expiring-lot/' + product + '/2030-01-02', token=token)
        self.assertEqual(status, 200, item)
        self.assertEqual(item['inventoryId'], second)
        status, result = api.rest_request('GET', '/next-expiring-lot/' + product + '/2030-01-03', token=token)
        self.assertEqual(status, 404, result)
        status, result = api.rest_request('GET', '/next-expiring-lot/' + product + '/not-a-date', token=token)
        self.assertEqual(status, 400, result)
        status, result = api.rest_request('GET', '/next-expiring-lot/UNKNOWN-PRODUCT/2030-01-01', token=token)
        self.assertEqual(status, 404, result)


if __name__ == '__main__':
    unittest.main(verbosity=2)
