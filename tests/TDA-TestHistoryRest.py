"""Exercise the same history endpoint for the current ISO year and five prior years."""
from datetime import date
import importlib.util
import os
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('csv_rest', Path(__file__).with_name('TDA-TestCsvImportation.py'))
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)


class HistoryRestTests(unittest.TestCase):
    def test_six_years(self):
        anchor = date.fromisoformat(os.environ.get('TDA_HISTORY_AS_OF', date.today().isoformat()))
        current_year, week, _ = anchor.isocalendar()
        status, login = api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        for year in range(current_year, current_year - 6, -1):
            status, data = api.rest_request('GET', f'/history/{year}/{week}', token=login['access_token'])
            with self.subTest(year=year, week=week):
                try:
                    date.fromisocalendar(year, week, 1)
                except ValueError:
                    self.assertEqual(status, 400, data)
                    continue
                self.assertEqual(status, 200, data)
                self.assertEqual((data['year'], data['week'], data['source']), (year, week, 'SYNTHETIC'))
                self.assertEqual(len(data['ranking']), 3)
                self.assertEqual(len(data['stock']), 6)
                self.assertEqual(len(data['stockTotals']), 3)
                self.assertEqual({row['areaId'] for row in data['stock']}, {'A', 'B'})
                self.assertEqual([row['productId'] for row in data['ranking']], ['PART-DECOR', 'PART-LIGHTS', 'PART-FIR'])
                self.assertEqual(data['assortmentCount'], 20)
                self.assertEqual(data['ranking'][0]['assortmentQuantity'], 120)
                self.assertEqual(data['stockTotals'][0]['quantity'], 2 * data['stock'][0]['quantity'])
                self.assertTrue(all(row['quantity'] > 0 for row in data['stock']))


if __name__ == '__main__':
    unittest.main(verbosity=2)
