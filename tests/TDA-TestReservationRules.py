"""Verify outstanding orders include existing and partially shipped lines."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('reservation_rules', Path(__file__).resolve().parents[1] / 'src' / 'TDA-ReservationRules.py')
rules = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rules)


class ReservationRulesTests(unittest.TestCase):
    def test_partial_and_multiple_shipments_leave_only_outstanding_quantities(self):
        orders = [{'id': 'historic', 'productId': 'KIT', 'quantity': 10},
                  {'id': 'new', 'productId': 'FIR', 'quantity': 4},
                  {'id': 'complete', 'productId': 'BALL', 'quantity': 2}]
        shipped = [{'salesOrderLineId': 'historic', 'quantity': 2},
                   {'salesOrderLineId': 'historic', 'quantity': 3},
                   {'salesOrderLineId': 'complete', 'quantity': 2}]
        self.assertEqual(rules.outstanding_lines(orders, shipped),
                         [{'productId': 'KIT', 'quantity': '5'},
                          {'productId': 'FIR', 'quantity': '4'}])

    def test_overdelivery_is_not_silently_discarded(self):
        with self.assertRaisesRegex(ValueError, 'exceeds'):
            rules.outstanding_lines([{'id': 'a', 'productId': 'FIR', 'quantity': 2}],
                                    [{'salesOrderLineId': 'a', 'quantity': 3}])


if __name__ == '__main__':
    unittest.main()
