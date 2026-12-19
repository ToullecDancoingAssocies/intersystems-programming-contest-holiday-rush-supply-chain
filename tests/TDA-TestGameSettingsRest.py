"""Verify per-game snapshots against the real REST API and IRIS database."""
import importlib.util
import os
from pathlib import Path
import subprocess
import unittest
from decimal import Decimal
import uuid

spec = importlib.util.spec_from_file_location('settings_rest', Path(__file__).with_name('TDA-TestWarehouseSettingsRest.py'))
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)


class GameSettingsRestTests(unittest.TestCase):
    def test_sql_null_is_returned_as_json_null(self):
        key = 'TDA_TEST_NULL_' + uuid.uuid4().hex.upper()
        commands = ['set r=##class(%SQL.Statement).%ExecDirect(,"INSERT INTO SC_Data.TDAWarehouseSetting (SettingKey,SettingValue,Unit,Description) VALUES (\'' + key + '\',NULL,\'ratio\',\'Temporary test\')") write "INSERT=",r.%SQLCODE,!', 'halt']
        result = subprocess.run(['docker', 'exec', '-i', os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur'), 'iris', 'session', 'IRIS', '-U', 'SC'], input='\n'.join(commands)+'\n', text=True, capture_output=True, timeout=30)
        self.assertIn('INSERT=0', result.stdout, result.stdout + result.stderr)
        try:
            status, login = api.request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
            self.assertEqual(status, 200)
            token = login['access_token']
            status, values = api.request('GET', '/warehouse-settings', token=token)
            self.assertEqual(status, 200)
            self.assertIsNone(next(item['value'] for item in values['settings'] if item['key'] == key))
            status, run = api.request('POST', '/game-runs', {'gameId': key, 'durationSeconds': 60, 'hourSeconds': 1}, token)
            self.assertEqual(status, 201, run)
            status, snapshot = api.request('GET', '/game-runs/' + run['runId'] + '/settings', token=token)
            self.assertEqual(status, 200, snapshot)
            self.assertIsNone(snapshot['configuration']['settings'][key]['value'])
        finally:
            commands = ['set r=##class(%SQL.Statement).%ExecDirect(,"DELETE FROM SC_Data.TDAWarehouseSetting WHERE SettingKey=\'' + key + '\'") write "DELETE=",r.%SQLCODE,!', 'halt']
            result = subprocess.run(['docker', 'exec', '-i', os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur'), 'iris', 'session', 'IRIS', '-U', 'SC'], input='\n'.join(commands)+'\n', text=True, capture_output=True, timeout=30)
            self.assertIn('DELETE=0', result.stdout, result.stdout + result.stderr)

    def test_snapshot_is_immutable_and_preserves_unknowns(self):
        status, login = api.request('POST', '/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200)
        token = login['access_token']
        status, original = api.request('GET', '/warehouse-settings', token=token)
        self.assertEqual(status, 200)
        original_values = {item['key']: item['value'] for item in original['settings']}
        original_cost = original_values['PICKUP_COST']
        status, first = api.request('POST', '/game-runs', {'gameId': 'TDA-SNAPSHOT-TEST', 'durationSeconds': 60, 'hourSeconds': 1}, token)
        self.assertEqual(status, 201, first)
        status, roster = api.request('GET', '/game-runs/' + first['runId'] + '/employees', token=token)
        self.assertEqual(status, 200, roster)
        self.assertEqual([(item['team'], item['normalStart'], item['normalEnd']) for item in roster['employees']],
                         [(1, '06:00', '14:00'), (1, '06:00', '14:00'), (2, '14:00', '22:00')])
        try:
            self.assertEqual(api.request('PUT', '/warehouse-settings/PICKUP_COST', {'value': str(Decimal(original_cost) + Decimal('0.01'))}, token)[0], 200)
            status, second = api.request('POST', '/game-runs', {'gameId': 'TDA-SNAPSHOT-TEST', 'durationSeconds': 60, 'hourSeconds': 1}, token)
            self.assertEqual(status, 201, second)
            status, first_snapshot = api.request('GET', '/game-runs/' + first['runId'] + '/settings', token=token)
            self.assertEqual(status, 200, first_snapshot)
            status, second_snapshot = api.request('GET', '/game-runs/' + second['runId'] + '/settings', token=token)
            self.assertEqual(status, 200, second_snapshot)
            first_values = first_snapshot['configuration']['settings']
            second_values = second_snapshot['configuration']['settings']
            self.assertEqual(Decimal(first_values['PICKUP_COST']['value']), Decimal(original_cost))
            self.assertEqual(Decimal(second_values['PICKUP_COST']['value']), Decimal(original_cost) + Decimal('0.01'))
            self.assertEqual(first_values['STORAGE_USD_PER_KG_HOUR']['value'], original_values['STORAGE_USD_PER_KG_HOUR'])
            commands = ['set r=##class(%SQL.Statement).%ExecDirect(,"SELECT COUNT(*) FROM SC_Data.TDAGameRun WHERE ID=\'' + first['runId'] + '\' AND SettingsSnapshot IS NOT NULL")',
                        'if r.%Next() { write "TDA_SNAPSHOT_ROWS=",r.%GetData(1),! }', 'halt']
            result = subprocess.run(['docker', 'exec', '-i', os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur'), 'iris', 'session', 'IRIS', '-U', 'SC'], input='\n'.join(commands)+'\n', text=True, capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('TDA_SNAPSHOT_ROWS=1', result.stdout)
            roster_commands = ['set r=##class(%SQL.Statement).%ExecDirect(,"SELECT COUNT(*) FROM SC_Data.TDAEmployee WHERE RunID=\'' + first['runId'] + '\'")',
                               'if r.%Next() { write "TDA_EMPLOYEE_ROWS=",r.%GetData(1),! }', 'halt']
            result = subprocess.run(['docker', 'exec', '-i', os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur'), 'iris', 'session', 'IRIS', '-U', 'SC'], input='\n'.join(roster_commands)+'\n', text=True, capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('TDA_EMPLOYEE_ROWS=3', result.stdout)
        finally:
            self.assertEqual(api.request('PUT', '/warehouse-settings/PICKUP_COST', {'value': original_cost}, token)[0], 200)


if __name__ == '__main__':
    unittest.main()
