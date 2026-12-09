"""Load five years plus the current ISO year of synthetic history in IRIS."""
from datetime import date
import importlib.util
import os
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('demo_seed', Path(__file__).with_name('TDA-TestDemoSeed.py'))
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)


class HistoryDataTests(unittest.TestCase):
    def test_seed_and_verify_history(self):
        as_of = date.fromisoformat(os.environ.get('TDA_HISTORY_AS_OF', date.today().isoformat())).isoformat()
        output = demo.invoke_setup(['VerifyInsert()', 'SeedHistory("' + as_of + '")', 'VerifyHistory("' + as_of + '")'])
        self.assertIn('TDA_INSERT_VERIFIED', output)
        self.assertIn('TDA_HISTORY_OK', output)
        self.assertIn('TDA_HISTORY_VERIFIED', output)


if __name__ == '__main__':
    unittest.main(verbosity=2)
