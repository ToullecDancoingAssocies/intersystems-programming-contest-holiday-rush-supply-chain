"""Install warehouse defaults in the real SC namespace without replacing values."""
import os
import subprocess
import unittest


class SettingsSetupTests(unittest.TestCase):
    def test_create_and_seed(self):
        commands = [
            'set s=$system.OBJ.Load("/opt/tda-python/TDA-WarehouseSetup.cls","ck")',
            'if $system.Status.IsOK(s) { set s=##class(TDA.WarehouseSetup).Initialize() }',
            'if $system.Status.IsOK(s) { do ##class(TDA.WarehouseSetup).Defaults() set r=##class(%SQL.Statement).%ExecDirect(,"SELECT COUNT(*) FROM SC_Data.TDAReservationControl WHERE ID=\'CONFIG\'") if r.%Next() write "TDA_CONFIG_LOCK_ROWS=",r.%GetData(1),! }',
            'if $system.Status.IsOK(s) { write "TDA_WAREHOUSE_SETUP_OK",! } else { write "TDA_WAREHOUSE_SETUP_ERROR ",$system.Status.GetErrorText(s),! }',
            'halt',
        ]
        result = subprocess.run(['docker', 'exec', '-i', os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur'),
                                 'iris', 'session', os.environ.get('TDA_IRIS_INSTANCE', 'IRIS'), '-U', 'SC'],
                                input='\n'.join(commands) + '\n', text=True, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('TDA_WAREHOUSE_SETUP_OK', result.stdout, result.stdout + result.stderr)
        self.assertIn('TDA_CONFIG_LOCK_ROWS=1', result.stdout, result.stdout + result.stderr)
        self.assertNotIn('TDA_WAREHOUSE_SETUP_ERROR', result.stdout)


if __name__ == '__main__':
    unittest.main()
