"""Charge les unites et les cinq referentiels par des tests reels."""
import argparse
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
REFERENCE_CSV = ('locations.csv', 'products.csv', 'suppliers.csv', 'customers.csv', 'carriers.csv')
UNIT_SQL_FILES = ('TDA-create-unit-of-measure.sql', 'TDA-add-si-imperial-units.sql',
                  'TDA-set-unit-conversion.sql')


def sql_statements(filename):
    text = (ROOT / 'models' / filename).read_text(encoding='utf-8')
    # Les scripts de reference ne contiennent pas de point-virgule dans les valeurs.
    without_comments = '\n'.join(line for line in text.splitlines() if not line.lstrip().startswith('--'))
    return [statement.strip() for statement in without_comments.split(';') if statement.strip()]


class ReferenceUnitTests(unittest.TestCase):
    def test_load_units(self):
        commands = ['SET failed=0']
        for filename in UNIT_SQL_FILES:
            for index, statement in enumerate(sql_statements(filename), 1):
                # L'echappement ObjectScript double les guillemets internes.
                statement = statement.replace('"', '""').replace('\n', ' ')
                commands.append(
                    'IF \'failed { TRY { SET r=##class(%SQL.Statement).%ExecDirect(,"' + statement
                    + '") IF r.%SQLCODE<0 { SET failed=1 WRITE "UNIT_SQL_ERROR '
                    + filename + ':' + str(index) + ' ",r.%SQLCODE," ",r.%Message,! } } '
                    'CATCH ex { SET failed=1 WRITE "UNIT_SQL_EXCEPTION '
                    + filename + ':' + str(index) + ' ",ex.DisplayString(),! } }'
                )
        commands.extend(['IF failed { WRITE "TDA_UNITS_FAILED",! } ELSE { WRITE "TDA_UNITS_OK",! }', 'HALT'])
        result = subprocess.run(
            ['docker', 'exec', '-i', os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur'),
             'iris', 'session', os.environ.get('TDA_IRIS_INSTANCE', 'IRIS'),
             '-U', os.environ.get('TDA_IRIS_NAMESPACE', 'SC')],
            input='\n'.join(commands) + '\n', text=True, capture_output=True, timeout=300,
        )
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn('TDA_UNITS_OK', output)
        self.assertNotIn('TDA_UNITS_FAILED', output)

    def test_load_demo_references(self):
        spec = importlib.util.spec_from_file_location('demo_seed', ROOT / 'tests' / 'TDA-TestDemoSeed.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        output = module.invoke_setup(['SeedReference()', 'VerifyReference()'])
        self.assertIn('TDA_DEMO_REFERENCE_OK', output)
        self.assertIn('TDA_DEMO_REFERENCE_VERIFIED', output)


def load_suite():
    spec = importlib.util.spec_from_file_location('tda_csv_reference_tests', ROOT / 'tests' / 'TDA-TestCsvImportation.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    suite = unittest.TestSuite([ReferenceUnitTests('test_load_units'), ReferenceUnitTests('test_load_demo_references')])
    for filename in REFERENCE_CSV:
        index = module.CSV_FILES.index(filename) + 1
        method = 'test_{:02d}_{}'.format(index, filename.removesuffix('.csv'))
        suite.addTest(module.CsvRestImportTests(method))
    return suite


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--list', action='store_true', help='Afficher les tests sans les executer')
    args = parser.parse_args()
    suite = load_suite()
    if args.list:
        for test in suite:
            print(test.id())
        return 0
    result = unittest.TextTestRunner(verbosity=2, failfast=True).run(suite)
    return 0 if result.wasSuccessful() and not result.skipped else 1


if __name__ == '__main__':
    sys.exit(main())
