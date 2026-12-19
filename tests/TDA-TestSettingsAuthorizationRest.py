"""Verify settings authorization using temporary IRIS users with distinct roles."""
import importlib.util
import os
from pathlib import Path
import subprocess
import unittest
import uuid

spec = importlib.util.spec_from_file_location('settings_rest', Path(__file__).with_name('TDA-TestWarehouseSettingsRest.py'))
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)


def security_session(commands):
    result = subprocess.run(['docker', 'exec', '-i', os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur'),
                             'iris', 'session', 'IRIS', '-U', '%SYS'],
                            input='\n'.join(commands + ['HALT']) + '\n', text=True, capture_output=True, timeout=60)
    if result.returncode or 'TDA_SECURITY_ERROR' in result.stdout:
        raise AssertionError(result.stdout + result.stderr)
    return result.stdout


def grant_sql(role):
    statements = ['GRANT SELECT ON SC_Data.TDAWarehouseSetting TO "' + role + '"',
                  'GRANT SELECT, UPDATE ON SC_Data.TDAReservationControl TO "' + role + '"']
    commands = ['SET r=##class(%SQL.Statement).%ExecDirect(,"' + statement.replace('"', '""') + '") WRITE "TDA_GRANT_CODE=",r.%SQLCODE," ",r.%Message,!'
                for statement in statements]
    result = subprocess.run(['docker', 'exec', '-i', os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur'),
                             'iris', 'session', 'IRIS', '-U', 'SC'], input='\n'.join(commands) + '\nHALT\n', text=True, capture_output=True, timeout=60)
    if result.returncode or result.stdout.count('TDA_GRANT_CODE=0') != len(statements):
        raise AssertionError(result.stdout + result.stderr)


class SettingsAuthorizationTests(unittest.TestCase):
    def test_player_denied_developer_allowed(self):
        suffix = uuid.uuid4().hex[:12].upper()
        role = 'TDA_TEST_PLAYER_' + suffix
        player = 'TDA_TEST_P_' + suffix
        developer = 'TDA_TEST_D_' + suffix
        # This password is limited to disposable local test accounts, deleted below.
        password = 'Tda-test-' + uuid.uuid4().hex + '9!'
        check = ' IF $SYSTEM.Status.IsError(sc) WRITE "TDA_SECURITY_ERROR ",$SYSTEM.Status.GetErrorText(sc),!'
        try:
            output = security_session([
                'SET sc=##class(Security.Roles).Create("' + role + '","Temporary test role","TDA_API:U,%DB_SC:RW","")' + check,
                'SET sc=##class(Security.Users).Create("' + player + '","' + role + '","' + password + '","Temporary player","SC","","",0,1,"Temporary test")' + check,
                'SET sc=##class(Security.Users).Create("' + developer + '","' + role + ',TDA_CONFIG_DEV","' + password + '","Temporary developer","SC","","",0,1,"Temporary test")' + check,
                'WRITE "TDA_SECURITY_CREATED",!',
            ])
            self.assertIn('TDA_SECURITY_CREATED', output)
            grant_sql(role)
            status, login = api.request('POST', '/login', {'user': player, 'password': password})
            self.assertEqual(status, 200, login)
            player_token = login['access_token']
            status, settings = api.request('GET', '/warehouse-settings', token=player_token)
            self.assertEqual(status, 200, settings)
            cost = next(item['value'] for item in settings['settings'] if item['key'] == 'PICKUP_COST')
            self.assertEqual(api.request('PUT', '/warehouse-settings/PICKUP_COST', {'value': cost}, player_token)[0], 403)
            status, login = api.request('POST', '/login', {'user': developer, 'password': password})
            self.assertEqual(status, 200, login)
            status, updated = api.request('PUT', '/warehouse-settings/PICKUP_COST', {'value': cost}, login['access_token'])
            self.assertEqual(status, 200, updated)
        finally:
            security_session([
                'IF ##class(Security.Users).Exists("' + player + '") { SET sc=##class(Security.Users).Delete("' + player + '")' + check + ' }',
                'IF ##class(Security.Users).Exists("' + developer + '") { SET sc=##class(Security.Users).Delete("' + developer + '")' + check + ' }',
                'IF ##class(Security.Roles).Exists("' + role + '") { SET sc=##class(Security.Roles).Delete("' + role + '")' + check + ' }',
            ])


if __name__ == '__main__':
    unittest.main()
