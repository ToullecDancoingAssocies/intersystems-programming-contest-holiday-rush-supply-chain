"""Calendar comparisons use two complete periods, including leap years."""
from datetime import datetime, date
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('rules', Path(__file__).resolve().parents[1] / 'src' / 'TDA-ProfitabilityRules.py')
rules = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rules)


class ProfitPeriodTests(unittest.TestCase):
    def test_calendar_boundaries(self):
        pairs = {entry[0]: entry[1:] for entry in rules.period_pairs(datetime(2023,1,1), datetime(2025,3,1))}
        self.assertEqual(pairs['MONTH'], (date(2025,1,1), date(2025,1,31), date(2025,2,1), date(2025,2,28)))
        self.assertEqual(pairs['YEAR'], (date(2023,1,1), date(2023,12,31), date(2024,1,1), date(2024,12,31)))
        leap = {entry[0]: entry[1:] for entry in rules.period_pairs(datetime(2023,1,1), datetime(2024,3,1))}
        self.assertEqual(leap['MONTH'][-1], date(2024,2,29))
        self.assertNotIn('MONTH', [entry[0] for entry in rules.period_pairs(datetime(2024,1,15), datetime(2024,3,1))])
        self.assertIn('WEEK', [entry[0] for entry in rules.period_pairs(datetime(2026,1,5), datetime(2026,1,19))])
        self.assertNotIn('WEEK', [entry[0] for entry in rules.period_pairs(datetime(2026,1,5,0,1), datetime(2026,1,19))])

    def test_completed_pairs_include_missed_weeks(self):
        pairs = list(rules.completed_pairs(datetime(2026,1,5), datetime(2026,1,26)))
        weeks = [entry for entry in pairs if entry[0] == 'WEEK']
        self.assertEqual(len(weeks), 2)
        self.assertEqual(weeks[0][3], date(2026,1,12))
        self.assertEqual(weeks[1][3], date(2026,1,19))


if __name__ == '__main__':
    unittest.main()
