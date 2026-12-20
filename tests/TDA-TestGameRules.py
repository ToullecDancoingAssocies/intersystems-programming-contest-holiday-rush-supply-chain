"""Boundary checks for timed game scoring and input validation."""
import importlib.util
from datetime import datetime
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('game_rules', Path(__file__).resolve().parents[1] / 'src' / 'TDA-GameRules.py')
rules = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rules)
engine_spec = importlib.util.spec_from_file_location('simulation_engine', Path(__file__).resolve().parents[1] / 'src' / 'TDA-SimulationEngine.py')
engine = importlib.util.module_from_spec(engine_spec)
engine_spec.loader.exec_module(engine)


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

    def test_indoor_reading_validation(self):
        game = {'game': {'id': 'test', 'simulatedStart': 'current-date-time',
                         'realDurationSeconds': 60, 'simulatedHourDurationSeconds': 10},
                'events': [{'id': 'sensor', 'type': 'environment_reading', 'sendStep': 1,
                            'areaId': 'A', 'temperature': 20, 'humidity': 50}]}
        self.assertEqual(rules.validate_game(game), game)
        game['events'][0]['areaId'] = 'SAMPLE'
        with self.assertRaises(ValueError):
            rules.validate_game(game)

    def test_game_clock_precision_matches_database(self):
        game = {'game': {'id': 'clock', 'simulatedStart': 'current-date-time',
                         'realDurationSeconds': 60, 'simulatedHourDurationSeconds': .0004},
                'events': [{'id': 'sensor', 'type': 'environment_reading', 'sendStep': 0,
                            'areaId': 'A', 'temperature': 20, 'humidity': 50}]}
        with self.assertRaises(ValueError):
            rules.validate_game(game)
        game['game']['simulatedHourDurationSeconds'] = .833
        self.assertEqual(rules.validate_game(game), game)

    def test_expiration_check_precedes_event_at_simulated_midnight(self):
        game = {'game': {'realDurationSeconds': 20, 'simulatedHourDurationSeconds': 10},
                'events': [{'id': 'reading', 'type': 'environment_reading', 'sendStep': .5}]}
        schedule = list(engine.game_schedule(game, datetime(2026, 12, 19, 23, 30)))
        self.assertEqual([(step, kind) for step, kind, _ in schedule],
                         [(0, 'expiration'), (.5, 'expiration'), (.5, 'event')])
        self.assertEqual(schedule[1][2], '2026-12-20')

    def test_attendance_is_observed_at_each_team_start(self):
        game = {'game': {'realDurationSeconds': 10, 'simulatedHourDurationSeconds': 1},
                'events': [{'id': 'order', 'type': 'customer_order', 'sendStep': 8.5}]}
        schedule = list(engine.game_schedule(game, datetime(2026, 12, 21, 5, 30)))
        self.assertEqual([(step, kind) for step, kind, _ in schedule],
                         [(0, 'expiration'), (.5, 'attendance'), (8.5, 'attendance'), (8.5, 'carrier-warning'), (8.5, 'event')])
        self.assertEqual([item[2]['team'] for item in schedule if item[1] == 'attendance'], [1, 2])

    def test_only_simultaneous_consecutive_readings_are_batched(self):
        a = {'id':'a','type':'environment_reading'}
        b = {'id':'b','type':'environment_reading'}
        order = {'id':'order','type':'customer_order'}
        schedule = [(1,'event',a),(1,'event',b),(1,'event',order),(2,'event',a)]
        result = list(engine.batch_reading_schedule(schedule))
        self.assertEqual([(x[0],x[1]) for x in result], [(1,'readings'),(1,'event'),(2,'readings')])
        self.assertEqual([x['id'] for x in result[0][2]], ['a','b'])


if __name__ == '__main__':
    unittest.main()
