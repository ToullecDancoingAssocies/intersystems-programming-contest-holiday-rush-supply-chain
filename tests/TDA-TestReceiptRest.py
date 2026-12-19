"""Test real receipt capture; records remain pending and do not alter stock."""
import importlib.util
import os
from pathlib import Path
import subprocess
import unittest

spec = importlib.util.spec_from_file_location('csv_rest', Path(__file__).with_name('TDA-TestCsvImportation.py'))
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)


class ReceiptTests(unittest.TestCase):
    def test_receipt_control(self):
        status, login = api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        body = {'supplierId': 'BHV', 'lines': [{'productId': 'PART-FIR', 'expected': 10, 'counted': 9, 'accepted': 8, 'rejected': 1, 'unit': 'EACH', 'condition': 'DAMAGED', 'reason': 'DAMAGE'}]}
        status, created = api.rest_request('POST', '/receipts', body, token)
        self.assertEqual(status, 201, created)
        self.assertEqual(created['status'], 'PENDING')
        self.assertFalse(created['availableForStock'])
        status, listing = api.rest_request('GET', '/receipts', token=token)
        self.assertEqual(status, 200, listing)
        self.assertIn(created['receiptId'], [item['receiptId'] for item in listing['receipts']])
        status, receipt = api.rest_request('GET', '/receipts/' + created['receiptId'], token=token)
        self.assertEqual(status, 200, receipt)
        self.assertEqual(receipt['status'], 'PENDING')
        self.assertEqual(float(receipt['lines'][0]['accepted']), 8)
        self.assertEqual(receipt['lines'][0]['reason'], 'DAMAGE')
        self.assertIn(receipt['shipmentId'], (None, ''))
        self.assertIn(receipt['lines'][0]['lotNumber'], (None, ''))
        receipt_id = created['receiptId']
        self.assertRegex(receipt_id, r'^[0-9a-f]{32}$')
        sql = ("SELECT COUNT(*) AS n FROM SC_Data.TDAGoodsReceipt r JOIN SC_Data.TDAGoodsReceiptLine l "
               "ON l.ReceiptID=r.ID WHERE r.ID='" + receipt_id + "' AND r.StatusCode='PENDING' "
               "AND r.ShipmentID IS NULL AND l.LotNumber IS NULL "
               "AND l.CountedQuantity=9 AND l.AcceptedQuantity=8 AND l.RejectedQuantity=1")
        command = 'SET r=##class(%SQL.Statement).%ExecDirect(,"' + sql + '") IF r.%Next() { WRITE "VERIFIED=",r.%Get("n"),! } ELSE { WRITE "SQL_ERROR=",r.%Message,! }'
        result = subprocess.run(['docker', 'exec', '-i', os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur'),
                                 'iris', 'session', os.environ.get('TDA_IRIS_INSTANCE', 'IRIS'),
                                 '-U', os.environ.get('TDA_IRIS_NAMESPACE', 'SC')],
                                input=command + '\nHALT\n', text=True, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('VERIFIED=1', result.stdout)
        body['lines'][0]['accepted'] = 7
        status, invalid = api.rest_request('POST', '/receipts', body, token)
        self.assertEqual(status, 400, invalid)
        clean = {'supplierId': 'BHV', 'lines': [{'productId': 'PART-FIR', 'expected': 1, 'counted': 1,
                  'accepted': 1, 'rejected': 0, 'unit': 'EACH', 'condition': 'GOOD'}]}
        status, created = api.rest_request('POST', '/receipts', clean, token)
        self.assertEqual(status, 201, created)
        status, result = api.rest_request('GET', '/receipts/' + created['receiptId'], token=token)
        self.assertEqual(status, 200, result)
        self.assertIn(result['lines'][0]['reason'], (None, ''))
        clean_id = created['receiptId']
        self.assertRegex(clean_id, r'^[0-9a-f]{32}$')
        sql = ("SELECT COUNT(*) AS n FROM SC_Data.TDAGoodsReceipt r JOIN SC_Data.TDAGoodsReceiptLine l "
               "ON l.ReceiptID=r.ID WHERE r.ID='" + clean_id + "' AND r.ShipmentID IS NULL "
               "AND l.LotNumber IS NULL AND l.ReasonCode IS NULL")
        command = 'SET r=##class(%SQL.Statement).%ExecDirect(,"' + sql + '") IF r.%Next() { WRITE "VERIFIED=",r.%Get("n"),! } ELSE { WRITE "SQL_ERROR=",r.%Message,! }'
        result = subprocess.run(['docker', 'exec', '-i', os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur'),
                                 'iris', 'session', os.environ.get('TDA_IRIS_INSTANCE', 'IRIS'),
                                 '-U', os.environ.get('TDA_IRIS_NAMESPACE', 'SC')],
                                input=command + '\nHALT\n', text=True, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('VERIFIED=1', result.stdout)


if __name__ == '__main__':
    unittest.main(verbosity=2)
