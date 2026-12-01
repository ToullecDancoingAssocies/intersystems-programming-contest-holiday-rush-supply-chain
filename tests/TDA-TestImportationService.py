import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

path = Path(__file__).resolve().parents[1] / 'src' / 'TDA-ImportationService.py'
spec = importlib.util.spec_from_file_location('tda_import_service', path)
service = importlib.util.module_from_spec(spec)
spec.loader.exec_module(service)


class Runner:
    def __init__(self, fail=False):
        self.fail = fail
        self.received = None

    def _settings(self):
        return None, None, None, {'products.csv': {
            'key_source': 'ID', 'columns': [{'source': {'value': 'Name'}}]}}

    def run_received(self, filename, path, import_id, schema_reviewed):
        self.received = path.read_text(encoding='utf-8')
        if self.fail:
            raise RuntimeError('erreur simulee')


class ImportationTests(unittest.TestCase):
    def test_success_archives_unique_received_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            runner = Runner()
            result = service.receive_and_import('products.csv', 'ID,Name\n1,Test\n', runner, tmp, schema_reviewed=True)
            self.assertEqual(runner.received, 'ID,Name\n1,Test\n')
            self.assertTrue((Path(tmp) / 'archived' / (result['import_id'] + '.csv')).is_file())
            self.assertEqual(list((Path(tmp) / 'incoming').iterdir()), [])

    def test_import_error_moves_file_to_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(service.ImportFailed) as ctx:
                service.receive_and_import('products.csv', 'ID,Name\n1,Test\n', Runner(True), tmp, schema_reviewed=True)
            self.assertTrue(Path(ctx.exception.destination).is_file())
            self.assertEqual(Path(ctx.exception.destination).parent.name, 'error')

    def test_invalid_name_or_headers_do_not_create_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, content in [('../products.csv', 'ID,Name\n'), ('products.csv', 'Wrong\n')]:
                with self.assertRaises(ValueError):
                    service.receive_and_import(name, content, Runner(), tmp, schema_reviewed=True)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_archive_failure_is_distinct_from_import_failure(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(service.os, 'replace', side_effect=OSError('disk')):
            with self.assertRaises(service.ArchiveFailed) as ctx:
                service.receive_and_import('products.csv', 'ID,Name\n1,Test\n', Runner(), tmp, schema_reviewed=True)
            self.assertTrue(Path(ctx.exception.destination).is_file())
            self.assertEqual(Path(ctx.exception.destination).parent.name, 'incoming')


if __name__ == '__main__':
    unittest.main()
