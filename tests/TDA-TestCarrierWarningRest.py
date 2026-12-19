"""Exercise the daily carrier check against REST and real IRIS data."""
from datetime import datetime, timedelta
import importlib.util
import json
import os
from pathlib import Path
import unittest
import uuid

spec = importlib.util.spec_from_file_location('fixture', Path(__file__).with_name('TDA-TestEnvironmentRest.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class CarrierWarningTests(unittest.TestCase):
    def test_warning_and_planned_visit(self):
        status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        for mode in ('none', 'planned', 'late'):
            with self.subTest(mode=mode):
                status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-WARNING-' + uuid.uuid4().hex, 'durationSeconds': 1000, 'hourSeconds': 1}, token)
                self.assertEqual(status, 201, run)
                start = datetime.fromisoformat(run['simulatedStart'])
                target = (start + timedelta(days=(7-start.weekday()) % 7)).replace(hour=15, minute=0, second=0, microsecond=0)
                if target <= start:
                    target += timedelta(days=7)
                delay = (target-start).total_seconds()/3600*.01
                shifted_epoch = float(run['startedEpoch']) - delay
                run_id = run['runId']
                fixture.sql_batch(["UPDATE SC_Data.TDAGameRun SET StartedEpoch=" + str(shifted_epoch) + ",HourSeconds=0.010 WHERE ID='" + run_id + "'"])
                day = target.date().isoformat()
                if mode != 'none':
                    planned = day + (' 13:00:00' if mode == 'planned' else ' 14:30:00')
                    payload = json.dumps({'plannedAt': planned}, separators=(',', ':'))
                    event_id = uuid.uuid4().hex
                    fixture.sql_batch(["INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES ('" + event_id + "','" + run_id + "','CARRIER_VISIT',CAST('" + day + " 16:00:00' AS TIMESTAMP),'PENDING','" + payload + "')"])
                    self.addCleanup(fixture.sql_batch, ["UPDATE SC_Data.TDASimulationEvent SET Status='CANCELLED' WHERE ID='" + event_id + "'"])
                path = '/game-runs/' + run_id + '/carrier-requests/daily-warning/' + day
                status, result = fixture.api.rest_request('POST', path, {}, token)
                self.assertEqual(status, 200, result)
                self.assertEqual(result['alertCreated'], mode != 'planned')
                self.assertFalse(result['duplicate'])
                status, repeat = fixture.api.rest_request('POST', path, {}, token)
                self.assertEqual(status, 200, repeat)
                self.assertTrue(repeat['duplicate'])
                self.assertEqual(repeat['alertCreated'], mode != 'planned')
                self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAAlert WHERE AlertType='CARRIER_NO_VISIT' AND Message LIKE '%" + run_id + "%'"), int(mode != 'planned'))


if __name__ == '__main__':
    unittest.main()
