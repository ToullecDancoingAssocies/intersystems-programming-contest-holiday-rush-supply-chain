"""Lance tous les tests REST d'integration, avec arret au premier echec."""
import argparse
import importlib.util
import os
from pathlib import Path
import sys
import unittest


TEST_DIR = Path(__file__).resolve().parent
TEST_MODULES = ('TDA-TestRestImportation.py', 'TDA-TestCsvImportation.py')


def load_suite():
    # Ces indicateurs activent aussi le cycle JWT complet dans le module existant.
    os.environ['TDA_TEST_REST'] = '1'
    os.environ['TDA_TEST_JWT_LOGIN'] = '1'
    suite = unittest.TestSuite()
    for index, filename in enumerate(TEST_MODULES):
        spec = importlib.util.spec_from_file_location('tda_integration_tests_{}'.format(index), TEST_DIR / filename)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(module))
    return suite


def list_tests(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from list_tests(test)
        else:
            yield test.id()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--list', action='store_true', help='Afficher les tests sans les executer')
    args = parser.parse_args()
    suite = load_suite()
    if args.list:
        for test in list_tests(suite):
            print(test)
        print('{} tests'.format(suite.countTestCases()))
        return 0
    result = unittest.TextTestRunner(verbosity=2, failfast=True).run(suite)
    return 0 if result.wasSuccessful() and not result.skipped else 1


if __name__ == '__main__':
    sys.exit(main())
