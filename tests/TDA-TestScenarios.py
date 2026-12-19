"""Check provisional scenario duration, validity and increasing demand spread."""
import importlib.util
from pathlib import Path
import statistics
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('game_rules', ROOT / 'src' / 'TDA-GameRules.py')
rules = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rules)


class ScenarioTests(unittest.TestCase):
    def test_scenarios_have_increasing_demand_variation(self):
        spreads = []
        for difficulty in ('easy', 'hard', 'catastrophic'):
            game = rules.load_game(ROOT / 'games' / ('TDA-' + difficulty + '.game'))
            self.assertEqual(len(game['events']), 90)
            self.assertEqual(game['game']['realDurationSeconds'], 1800)
            self.assertAlmostEqual(game['game']['simulatedHourDurationSeconds'] * 24, 20, delta=0.01)
            quantities = [event['lines'][0]['quantity'] for event in game['events']]
            self.assertTrue(all(quantity > 0 for quantity in quantities))
            spreads.append(statistics.pstdev(quantities))
        self.assertLess(spreads[0], spreads[1])
        self.assertLess(spreads[1], spreads[2])


if __name__ == '__main__':
    unittest.main()
