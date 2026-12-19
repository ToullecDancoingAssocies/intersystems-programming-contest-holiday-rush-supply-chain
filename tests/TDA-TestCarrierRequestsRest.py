"""Verify carrier request persistence and dispatch against the real SIM actor."""
import importlib.util
import os
from pathlib import Path
import unittest
import uuid

spec = importlib.util.spec_from_file_location('fixture', Path(__file__).with_name('TDA-TestEnvironmentRest.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class CarrierRequestsRestTests(unittest.TestCase):
    def test_request_dispatch_and_retry(self):
        status, login = fixture.api.rest_request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, login)
        token = login['access_token']
        status, run = fixture.api.rest_request('POST', '/game-runs', {'gameId': 'TDA-CARRIER-' + uuid.uuid4().hex, 'durationSeconds': 120, 'hourSeconds': 1}, token)
        self.assertEqual(status, 201, run)
        path = '/game-runs/' + run['runId'] + '/carrier-requests'
        body = {'requestId': 'test-' + uuid.uuid4().hex, 'carrierId': 'CAR001', 'trigger': 'AUTOMATIC', 'visitType': 'STANDARD'}
        event_id = visit_id = None
        try:
            status, created = fixture.api.rest_request('POST', path, body, token)
            self.assertEqual(status, 201, created)
            event_id = created['eventId']
            self.assertFalse(created['carrierContacted'])
            status, replay = fixture.api.rest_request('POST', path, body, token)
            self.assertEqual(status, 200, replay)
            self.assertTrue(replay['duplicate'])
            self.assertEqual(fixture.api.rest_request('POST', path, dict(body, carrierId='CAR002'), token)[0], 409)
            status, dispatched = fixture.api.rest_request('POST', path + '/dispatch-due', {}, token)
            self.assertEqual(status, 200, dispatched)
            self.assertEqual(dispatched['processed'], 1)
            visit_id = dispatched['visitEventId']
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDASimulationEvent WHERE ID='" + event_id + "' AND EventType='CARRIER_REQUEST' AND Status='COMPLETED'"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDASimulationEvent WHERE ID='" + visit_id + "' AND EventType='CARRIER_VISIT' AND Status='PENDING'"), 1)
            status, again = fixture.api.rest_request('POST', path + '/dispatch-due', {}, token)
            self.assertEqual(status, 200, again)
            self.assertEqual(again['processed'], 0)
            # Move only the test visit forward, after its request time.
            status, details = fixture.api.rest_request('GET', '/game-runs/' + run['runId'], token=token)
            self.assertEqual(status, 200, details)
            fixture.sql_batch(["UPDATE SC_Data.TDASimulationEvent SET ScheduledAt=CAST('" + details['simulatedNow'] + "' AS TIMESTAMP) WHERE ID='" + visit_id + "'"])
            status, arrival = fixture.api.rest_request('POST', path + '/process-arrivals', {}, token)
            self.assertEqual(status, 200, arrival)
            self.assertEqual(arrival['processed'], 1)
            self.assertFalse(arrival['handoverProcessed'])
            status, settings = fixture.api.rest_request('GET', '/game-runs/' + run['runId'] + '/settings', token=token)
            self.assertEqual(status, 200, settings)
            self.assertEqual(float(arrival['costIncurred']), float(settings['configuration']['settings']['PICKUP_COST']['value']))
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDASimulationEvent WHERE ID='" + visit_id + "' AND Status='ARRIVED'"), 1)
            status, again = fixture.api.rest_request('POST', path + '/process-arrivals', {}, token)
            self.assertEqual(status, 200, again)
            self.assertEqual(again['processed'], 0)
            self.assertEqual(fixture.api.rest_request('POST', path, dict(body, requestId='bad-' + uuid.uuid4().hex, visitType='OVERSIZED'), token)[0], 409)
        finally:
            updates = []
            for item in (event_id, visit_id):
                if item:
                    updates.append("UPDATE SC_Data.TDASimulationEvent SET Status='CANCELLED' WHERE ID='" + item + "'")
            if updates:
                fixture.sql_batch(updates)


if __name__ == '__main__':
    unittest.main()
