import importlib.util
import json
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

path = Path(__file__).resolve().parents[1] / 'src' / 'TDA-ImportationHttp.py'
spec = importlib.util.spec_from_file_location('tda_import_http', path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class Stream:
    def __init__(self, chunks):
        self.chunks = list(chunks)

    @property
    def AtEnd(self):
        return not self.chunks

    def Read(self):
        return self.chunks.pop(0)


class ImportFailed(Exception):
    pass


class ArchiveFailed(Exception):
    pass


class Tests(unittest.TestCase):
    def test_disabled_does_not_read_or_import(self):
        with patch.dict(os.environ, {'TDA_IMPORT_SCHEMA_REVIEWED': '0'}):
            result = json.loads(module.handle('products.csv', Stream(['ID,Name'])))
        self.assertEqual(result['http_status'], 503)

    def test_stream_and_runner_are_passed_to_service(self):
        calls = []
        def receive(filename, content, runner, schema_reviewed):
            calls.append((filename, content, runner, schema_reviewed))
            return {'import_id': 'abc', 'status': 'imported'}
        service = SimpleNamespace(receive_and_import=receive, ImportFailed=ImportFailed, ArchiveFailed=ArchiveFailed)
        runner = object()
        with patch.dict(os.environ, {'TDA_IMPORT_SCHEMA_REVIEWED': '1'}), patch.object(module, '_load', side_effect=[service, runner]):
            result = json.loads(module.handle('products.csv', Stream(['ID,', 'Name\n1,été\n'])))
        self.assertEqual(result['http_status'], 200)
        self.assertEqual(calls, [('products.csv', 'ID,Name\n1,été\n', runner, True)])

    def test_invalid_csv_is_reported_as_bad_request(self):
        def reject(*args, **kwargs):
            raise ValueError('Colonnes CSV manquantes : Name')
        service = SimpleNamespace(receive_and_import=reject, ImportFailed=ImportFailed, ArchiveFailed=ArchiveFailed)
        with patch.dict(os.environ, {'TDA_IMPORT_SCHEMA_REVIEWED': '1'}), patch.object(module, '_load', side_effect=[service, object()]):
            result = json.loads(module.handle('products.csv', Stream(['ID\n1\n'])))
        self.assertEqual(result['http_status'], 400)


if __name__ == '__main__':
    unittest.main()
