"""Boundary checks for timed game scoring and input validation."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('game_rules', Path(__file__).resolve().parents[1] / 'src' / 'TDA-GameRules.py')
rules = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rules)


class GameRulesTests(unittest.TestCase):
    def test_scoring_boundaries(self):
        self.assertEqual(rules.score_order(2, 1.99), 3)
        self.assertEqual(rules.score_order(2, 2), 1)
        self.assertEqual(rules.score_order(2, 4), 1)
        self.assertEqual(rules.score_order(2, 4.01), 0)
        self.assertEqual(rules.score_order(2, None), 0)

    def test_original_game(self):
        path = Path(__file__).resolve().parents[1] / 'games' / 'three-orders.game'
        self.assertEqual(len(rules.load_game(path)['events']), 3)


if __name__ == '__main__':
    unittest.main()
