"""Exercise the import production in USER without stopping the SCO production."""
import os
import subprocess
import unittest
import uuid

CONTAINER = os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur')


def session(commands):
    result = subprocess.run(['docker', 'exec', '-i', CONTAINER, 'iris', 'session', 'IRIS', '-U', 'USER'],
                            input='\n'.join(commands + ['HALT']) + '\n', text=True, capture_output=True, timeout=90)
    if result.returncode:
        raise AssertionError(result.stdout + result.stderr)
    return result.stdout


def compile_test_classes():
    files = ('TDA-ImportRequest.cls', 'TDA-ImportResponse.cls', 'TDA-ImportBusinessService.cls',
             'TDA-ImportOperation.cls', 'TDA-ImportGateway.cls', 'TDA-ImportInstaller.cls',
             'TDA-ImportTestProduction.cls', 'TDA-ImportEmptyTestProduction.cls')
    commands = ['SET s=$SYSTEM.OBJ.Load("/opt/tda-python/' + name + '","ck") WRITE "LOAD_' + str(i) + '=",$SYSTEM.Status.IsOK(s)," ",$SYSTEM.Status.GetErrorText(s),!'
                for i, name in enumerate(files)]
    result = session(commands)
    for i, name in enumerate(files):
        if 'LOAD_' + str(i) + '=1' not in result:
            raise AssertionError('Could not compile ' + name + ': ' + result)


class ImportProductionTests(unittest.TestCase):
    def test_isolated_import(self):
        status = session(['SET s=##class(Ens.Director).GetProductionStatus(.n,.state) WRITE "PROD=",$GET(n),"|",$GET(state),!'])
        if 'PROD=|2' not in status:
            self.skipTest('USER already has an active or unavailable production')
        tables = session(['SET r=##class(%SQL.Statement).%ExecDirect(,"SELECT COUNT(*) FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA=\'SC_Data\' AND TABLE_NAME=\'Carrier\'") IF r.%Next() WRITE "TABLES=",r.%GetData(1),!'])
        if 'TABLES=0' not in tables:
            self.skipTest('USER already has SC_Data.Carrier; refusing to alter it')
        compile_test_classes()
        carrier = 'TDA-PROD-' + uuid.uuid4().hex
        created = False
        try:
            result = session(['SET r=##class(%SQL.Statement).%ExecDirect(,"CREATE TABLE SC_Data.Carrier (uid VARCHAR(256) NOT NULL PRIMARY KEY, name VARCHAR(256), type VARCHAR(256), status VARCHAR(256))") WRITE "CREATE=",r.%SQLCODE," ",r.%Message,!'])
            self.assertIn('CREATE=0', result, result)
            created = True
            result = session(['SET s=##class(Ens.Director).StartProduction("TDA.ImportTestProduction") WRITE "START=",$SYSTEM.Status.IsOK(s)," ",$SYSTEM.Status.GetErrorText(s),!'])
            self.assertIn('START=1', result, result)
            result = session([
                'SET s=##class(Ens.Director).CreateBusinessService("TDA.ImportService",.svc) WRITE "SERVICE=",$SYSTEM.Status.IsOK(s)," ",$SYSTEM.Status.GetErrorText(s),!',
                'SET req=##class(TDA.ImportRequest).%New(),req.Filename="carriers.csv",req.CSV=##class(%Stream.GlobalCharacter).%New()',
                'DO req.CSV.Write("ID,Name,Type,Status"_$CHAR(10)_"' + carrier + ',Production Test,Common,Active"_$CHAR(10))',
                'SET s=svc.ProcessInput(req,.resp) WRITE "PROCESS=",$SYSTEM.Status.IsOK(s)," ",$SYSTEM.Status.GetErrorText(s),! IF $ISOBJECT(resp) WRITE "RESPONSE=",resp.ResultJSON,!',
                'SET r=##class(%SQL.Statement).%ExecDirect(,"SELECT COUNT(*) FROM SC_Data.Carrier WHERE uid=\'' + carrier + '\'") IF r.%Next() WRITE "IMPORTED=",r.%GetData(1),!',
                'SET stream=##class(%Stream.TmpCharacter).%New() DO stream.Write("ID,Name,Type,Status"_$CHAR(10)_"' + carrier + '-G,Gateway Test,Common,Active"_$CHAR(10))',
                'WRITE "GATEWAY=",##class(TDA.ImportGateway).Execute("carriers.csv",stream),!',
                'SET r=##class(%SQL.Statement).%ExecDirect(,"SELECT COUNT(*) FROM SC_Data.Carrier WHERE uid=\'' + carrier + '-G\'") IF r.%Next() WRITE "GATEWAY_IMPORTED=",r.%GetData(1),!',
                'SET req=##class(TDA.ImportRequest).%New(),req.Filename="unknown.csv",req.CSV=##class(%Stream.GlobalCharacter).%New() DO req.CSV.Write("ID"_$CHAR(10))',
                'SET s=svc.ProcessInput(req,.resp) WRITE "INVALIDPROCESS=",$SYSTEM.Status.IsOK(s),! IF $ISOBJECT(resp) WRITE "INVALIDRESPONSE=",resp.ResultJSON,!',
            ])
            self.assertIn('SERVICE=1', result, result)
            self.assertIn('PROCESS=1', result, result)
            self.assertIn('"http_status": 200', result, result)
            self.assertIn('IMPORTED=1', result, result)
            self.assertIn('GATEWAY={"http_status": 200', result, result)
            self.assertIn('GATEWAY_IMPORTED=1', result, result)
            self.assertIn('INVALIDPROCESS=1', result, result)
            self.assertIn('"http_status": 400', result, result)
        finally:
            result = session(['SET s=##class(Ens.Director).GetProductionStatus(.n,.state) IF n="TDA.ImportTestProduction" { SET s=##class(Ens.Director).StopProduction() WRITE "STOP=",$SYSTEM.Status.IsOK(s)," ",$SYSTEM.Status.GetErrorText(s),! }'])
            if created:
                dropped = session(['SET r=##class(%SQL.Statement).%ExecDirect(,"DROP TABLE SC_Data.Carrier") WRITE "DROP=",r.%SQLCODE," ",r.%Message,!'])
                self.assertIn('DROP=0', dropped, dropped)


if __name__ == '__main__':
    unittest.main()
