"""Deterministic checks of pure game rules, without pretending to test IRIS."""
import importlib.util
from datetime import datetime
from decimal import Decimal
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('warehouse_rules', Path(__file__).resolve().parents[1] / 'src' / 'TDA-WarehouseRules.py')
rules = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rules)


class WarehouseRulesTests(unittest.TestCase):
    def test_sample_quantity_half_up(self):
        self.assertEqual([rules.sample_quantity(n) for n in (0, 24, 25, 50, 74, 75)], [0, 0, 1, 1, 1, 2])
        with self.assertRaises(ValueError):
            rules.sample_quantity('1.5')
        with self.assertRaises(ValueError):
            rules.sample_quantity(-1)

    def test_carrier_deadline_weekend_and_missed_visit(self):
        arrival, missed = rules.carrier_arrival(datetime(2026, 12, 11, 16, 30), [10800, 3600])
        self.assertEqual(arrival, datetime(2026, 12, 14, 10))
        self.assertEqual(str(missed[0]), '2026-12-11')
        self.assertEqual(rules.carrier_arrival(datetime(2026, 12, 12, 11), [7200])[0], datetime(2026, 12, 14, 11))
        self.assertEqual(rules.carrier_arrival(datetime(2026, 12, 14, 16, 30), [3600])[0], datetime(2026, 12, 14, 17, 30))

    def test_forecast_and_selection(self):
        plan = rules.automatic_pickups([('a', 100), ('b', 100), ('c', 50), ('large', 101)], 100)
        self.assertEqual(plan, {'oversized': ['large'], 'standardVisits': 2, 'unallocatedForecastKg': Decimal(50)})
        self.assertEqual(rules.select_ready_packages([('a', 1, 90), ('b', 2, 15), ('c', 3, 10)], 100), ['a', 'c'])

    def test_work_and_pay(self):
        self.assertEqual(rules.work_progress(10, 2, '.5', 10), 0)
        self.assertEqual(rules.work_progress(10, 1, '.6', 10), 4)
        self.assertEqual(rules.overtime_pay(10, 8, '.25'), 84)
        with self.assertRaises(ValueError):
            rules.overtime_pay(10.5, 8, '.25')

    def test_inspection_and_rounding(self):
        self.assertEqual(rules.inspection_result('.009', '.01', '.20'), 'LOSS')
        self.assertEqual(rules.inspection_result('.01', '.01', '.20'), 'REPAIR')
        self.assertEqual(rules.inspection_result('.21', '.01', '.20'), 'GOOD')
        amounts = rules.allocate_amount(50, [('a', 1), ('b', 1), ('c', 1)])
        self.assertEqual(sum(amounts.values()), Decimal(50))
        self.assertEqual(amounts['a'], Decimal('16.67'))
        with self.assertRaises(ValueError):
            rules.allocate_amount(50, [('a', 0)])

    def test_absence_and_profitability(self):
        self.assertEqual(rules.absence_probability(10, '.01', '.005'), Decimal('.06'))
        self.assertEqual(rules.absence_probability(1000, '.01', '.005'), Decimal(1))
        self.assertEqual(rules.package_labor_cost(1000, 500, 10), 20)
        with self.assertRaises(ValueError):
            rules.package_labor_cost(1000, 0, 10)
        result = rules.employee_profitability(1000, 200, [('a', 8), ('b', 8)], [('a', 64), ('b', 64)])
        self.assertEqual(result, {'a': Decimal(336), 'b': Decimal(336)})
        self.assertEqual(rules.employee_profitability(1000, 200, [('a', 0)], [('a', 0)]), {})


if __name__ == '__main__':
    unittest.main()
