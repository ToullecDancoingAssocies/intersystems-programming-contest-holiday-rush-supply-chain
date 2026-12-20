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
        spreads, temperatures, humidities, excursions = [], [], [], []
        for difficulty in ('easy', 'hard', 'catastrophic'):
            game = rules.load_game(ROOT / 'games' / ('TDA-' + difficulty + '.game'))
            orders = [event for event in game['events'] if event['type'] == 'customer_order']
            readings = [event for event in game['events'] if event['type'] == 'environment_reading']
            self.assertEqual(len(orders), 90)
            self.assertEqual(len(readings), 720)
            self.assertEqual({event['areaId'] for event in readings}, {'A', 'B'})
            temperatures.append(statistics.pstdev(event['temperature'] for event in readings))
            humidities.append(statistics.pstdev(event['humidity'] for event in readings))
            excursions.append(sum(not (16 <= event['temperature'] <= 24 and 40 <= event['humidity'] <= 60) for event in readings))
            self.assertEqual(game['game']['realDurationSeconds'], 1800)
            self.assertAlmostEqual(game['game']['simulatedHourDurationSeconds'] * 24, 20, delta=0.01)
            quantities = [event['lines'][0]['quantity'] for event in orders]
            self.assertTrue(all(quantity > 0 for quantity in quantities))
            spreads.append(statistics.pstdev(quantities))
        self.assertLess(spreads[0], spreads[1])
        self.assertLess(spreads[1], spreads[2])
        self.assertLess(temperatures[0], temperatures[1])
        self.assertLess(temperatures[1], temperatures[2])
        self.assertLess(humidities[0], humidities[1])
        self.assertLess(humidities[1], humidities[2])
        self.assertLess(excursions[0], excursions[1])
        self.assertLess(excursions[1], excursions[2])


if __name__ == '__main__':
    unittest.main()
