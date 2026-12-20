"""Reject game clocks that cannot be represented safely in IRIS."""
import importlib.util
import os
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('fixture', Path(__file__).with_name('TDA-TestEnvironmentRest.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class GameClockBoundsTests(unittest.TestCase):
    def test_invalid_precision_and_calendar_overflow_are_rejected(self):
        status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        for duration, speed in ((10, .0004), (.0004, 1), (604800, .001)):
            status, result = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-CLOCK-INVALID', 'durationSeconds': duration, 'hourSeconds': speed}, login['access_token'])
            self.assertEqual(status, 400, result)


if __name__ == '__main__':
    unittest.main()
