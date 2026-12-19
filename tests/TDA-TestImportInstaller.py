"""Install the import hosts in an isolated USER production without touching SCO."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('fixture', Path(__file__).with_name('TDA-TestImportProduction.py'))
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class ImportInstallerTests(unittest.TestCase):
    def test_install_and_replay(self):
        status = fixture.session(['SET s=##class(Ens.Director).GetProductionStatus(.n,.state) WRITE "PROD=",$GET(n),"|",$GET(state),!'])
        if 'PROD=|2' not in status:
            self.skipTest('USER already has an active or unavailable production')
        fixture.compile_test_classes()
        try:
            output = fixture.session([
                'SET s=##class(Ens.Director).StartProduction("TDA.ImportEmptyTestProduction") WRITE "START=",$SYSTEM.Status.IsOK(s)," ",$SYSTEM.Status.GetErrorText(s),!',
                'SET s=##class(TDA.ImportInstaller).Configure("TDA.ImportEmptyTestProduction") WRITE "INSTALL=",$SYSTEM.Status.IsOK(s)," ",$SYSTEM.Status.GetErrorText(s),!',
                'SET s=##class(TDA.ImportInstaller).Configure("TDA.ImportEmptyTestProduction") WRITE "REPLAY=",$SYSTEM.Status.IsOK(s)," ",$SYSTEM.Status.GetErrorText(s),!',
                'SET s=##class(Ens.Director).UpdateProduction() WRITE "UPDATE=",$SYSTEM.Status.IsOK(s)," ",$SYSTEM.Status.GetErrorText(s),!',
                'SET s=##class(Ens.Director).CreateBusinessService("TDA.ImportService",.svc) WRITE "SERVICE=",$SYSTEM.Status.IsOK(s)," ",$SYSTEM.Status.GetErrorText(s),!',
                'SET req=##class(TDA.ImportRequest).%New(),req.Filename="unknown.csv",req.CSV=##class(%Stream.GlobalCharacter).%New() DO req.CSV.Write("ID"_$CHAR(10))',
                'IF $ISOBJECT(svc) { SET s=svc.ProcessInput(req,.resp) WRITE "PROCESS=",$SYSTEM.Status.IsOK(s),! IF $ISOBJECT(resp) WRITE "RESPONSE=",resp.ResultJSON,! }',
                'SET stream=##class(%Stream.TmpCharacter).%New() DO stream.Write("ID"_$CHAR(10)) WRITE "GATEWAY=",##class(TDA.ImportGateway).Execute("unknown.csv",stream),!',
            ])
            for expected in ('START=1', 'INSTALL=1', 'REPLAY=1', 'UPDATE=1', 'SERVICE=1', 'PROCESS=1', 'GATEWAY={"http_status": 400'):
                self.assertIn(expected, output, output)
            output = fixture.session([
                'SET s=##class(Ens.Director).StopProduction() WRITE "STOP=",$SYSTEM.Status.IsOK(s)," ",$SYSTEM.Status.GetErrorText(s),!',
                'SET s=##class(Ens.Director).StartProduction("TDA.ImportEmptyTestProduction") WRITE "RESTART=",$SYSTEM.Status.IsOK(s)," ",$SYSTEM.Status.GetErrorText(s),!',
                'SET s=##class(Ens.Director).CreateBusinessService("TDA.ImportService",.svc) WRITE "SERVICEAFTER=",$SYSTEM.Status.IsOK(s)," ",$SYSTEM.Status.GetErrorText(s),!',
            ])
            for expected in ('STOP=1', 'RESTART=1', 'SERVICEAFTER=1'):
                self.assertIn(expected, output, output)
        finally:
            fixture.session(['SET s=##class(Ens.Director).GetProductionStatus(.n,.state) IF n="TDA.ImportEmptyTestProduction" { SET s=##class(Ens.Director).StopProduction() WRITE "STOP=",$SYSTEM.Status.IsOK(s)," ",$SYSTEM.Status.GetErrorText(s),! }'])


if __name__ == '__main__':
    unittest.main()
