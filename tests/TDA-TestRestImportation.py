"""Tests d'integration REST opt-in. Ils modifient la base en mode import."""
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
BASE_URL = os.environ.get('TDA_TEST_BASE_URL', 'http://localhost:54774/api/compass/v1').rstrip('/')
TOKEN = os.environ.get('TDA_TEST_ACCESS_TOKEN', '')


def ordered_csv():
    mapping = json.loads((ROOT / 'models' / 'TDA-import-mapping.json').read_text(encoding='utf-8'))
    return sorted((ROOT / 'data' / name for name in mapping), key=lambda path: (path.stat().st_size, path.name))


class ReferenceTests(unittest.TestCase):
    def test_reference_files_exist_and_are_ordered_by_size(self):
        files = ordered_csv()
        self.assertTrue(files)
        sizes = [path.stat().st_size for path in files]
        self.assertEqual(sizes, sorted(sizes))


def request(method, path, body=None, authenticated=True, content_type='application/json', token=None):
    headers = {'Content-Type': content_type}
    access_token = TOKEN if token is None else token
    if authenticated and access_token:
        headers['Authorization'] = 'Bearer ' + access_token
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode('utf-8')
    try:
        response = urlopen(Request(BASE_URL + path, data=data, headers=headers, method=method), timeout=300)
    except HTTPError as exc:
        response = exc
    with response:
        raw = response.read().decode('utf-8', errors='replace')
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = raw
        return response.status, payload


class RequestUnitTests(unittest.TestCase):
    def test_explicit_token_is_sent_as_bearer(self):
        class FakeResponse:
            status = 200
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
            def read(self):
                return b'{"status":"authenticated"}'

        with patch(__name__ + '.urlopen', return_value=FakeResponse()) as mock_open:
            status, body = request('GET', '/auth-check', token='test-token')
        sent = mock_open.call_args.args[0]
        self.assertEqual(sent.get_header('Authorization'), 'Bearer test-token')
        self.assertEqual(status, 200)
        self.assertEqual(body['status'], 'authenticated')

    def test_anonymous_request_does_not_send_token(self):
        class FakeResponse:
            status = 401
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
            def read(self):
                return b''

        with patch(__name__ + '.urlopen', return_value=FakeResponse()) as mock_open:
            status, _ = request('POST', '/refresh', {'refresh_token': 'invalid'}, authenticated=False)
        sent = mock_open.call_args.args[0]
        self.assertIsNone(sent.get_header('Authorization'))
        self.assertEqual(status, 401)


@unittest.skipUnless(os.environ.get('TDA_TEST_REST') == '1', 'Definir TDA_TEST_REST=1 pour tester le serveur')
class RestContractTests(unittest.TestCase):
    def test_import_requires_authentication(self):
        status, _ = request('POST', '/importation', {}, authenticated=False)
        self.assertEqual(status, 401)

    def test_authenticated_user_and_namespace(self):
        self.assertTrue(TOKEN, 'Definir TDA_TEST_ACCESS_TOKEN sans afficher le jeton')
        status, result = request('GET', '/auth-check')
        self.assertEqual(status, 200)
        self.assertEqual(result['status'], 'authenticated')
        self.assertEqual(result['namespace'], 'SC')

    def test_invalid_body_is_rejected(self):
        self.assertTrue(TOKEN, 'Definir TDA_TEST_ACCESS_TOKEN sans afficher le jeton')
        status, _ = request('POST', '/importation', {})
        self.assertEqual(status, 400)


@unittest.skipUnless(os.environ.get('TDA_TEST_REST') == '1', 'Definir TDA_TEST_REST=1 pour tester le serveur')
class JwtRestTests(unittest.TestCase):
    def test_invalid_access_token_is_rejected(self):
        status, _ = request('GET', '/auth-check', token='invalid.jwt.token')
        self.assertEqual(status, 401)

    def test_invalid_refresh_token_is_rejected(self):
        status, _ = request('POST', '/refresh', {
            'grant_type': 'refresh_token', 'refresh_token': 'invalid.jwt.token'}, authenticated=False)
        self.assertEqual(status, 401)

    def test_invalid_login_is_rejected(self):
        status, _ = request('POST', '/login', {
            'user': 'TDA_TEST_NONEXISTENT_USER', 'password': 'invalid'}, authenticated=False)
        self.assertEqual(status, 401)

    @unittest.skipUnless(os.environ.get('TDA_TEST_JWT_LOGIN') == '1', 'Definir TDA_TEST_JWT_LOGIN=1 pour creer une session de test')
    def test_login_refresh_and_refresh_token_rotation(self):
        # Compte de demonstration du POC, personnalisable sur une autre instance.
        username = os.environ.get('TDA_TEST_USER', 'TDA')
        password = os.environ.get('TDA_TEST_PASSWORD', 'TDA')
        self.assertTrue(username and password, 'Definir TDA_TEST_USER et TDA_TEST_PASSWORD')
        status, login = request('POST', '/login', {'user': username, 'password': password}, authenticated=False)
        self.assertEqual(status, 200, 'Echec de la connexion JWT')
        self.assertIsInstance(login, dict)
        self.assertTrue(login.get('access_token') and login.get('refresh_token'), 'Jetons manquants')
        status, identity = request('GET', '/auth-check', token=login['access_token'])
        self.assertEqual(status, 200, 'Jeton initial refuse')
        self.assertEqual(identity.get('user'), username)
        self.assertEqual(identity.get('namespace'), 'SC')

        refresh_body = {'grant_type': 'refresh_token', 'refresh_token': login['refresh_token']}
        status, refreshed = request('POST', '/refresh', refresh_body, authenticated=False)
        self.assertEqual(status, 200, 'Echec du renouvellement JWT')
        self.assertIsInstance(refreshed, dict)
        self.assertTrue(refreshed.get('access_token') and refreshed.get('refresh_token'), 'Jetons renouveles manquants')
        self.assertTrue(refreshed['refresh_token'] != login['refresh_token'], 'Le refresh token doit changer')
        status, identity = request('GET', '/auth-check', token=refreshed['access_token'])
        self.assertEqual(status, 200, 'Nouveau jeton refuse')
        self.assertEqual(identity.get('user'), username)
        status, _ = request('POST', '/refresh', refresh_body, authenticated=False)
        self.assertEqual(status, 401, 'Un ancien refresh token ne doit pas etre reutilisable')


@unittest.skipUnless(os.environ.get('TDA_TEST_IMPORT') == '1', 'Definir TDA_TEST_IMPORT=1 pour charger les CSV dans IRIS')
class RestImportTests(unittest.TestCase):
    def test_import_csv_by_increasing_size(self):
        self.assertTrue(TOKEN, 'Definir TDA_TEST_ACCESS_TOKEN sans afficher le jeton')
        files = ordered_csv()
        selected = os.environ.get('TDA_TEST_FILENAME')
        if selected:
            files = [path for path in files if path.name == selected]
            self.assertTrue(files, 'Fichier absent du mapping : ' + selected)
        for path in files:
            print('\nImport {} ({} octets)'.format(path.name, path.stat().st_size), flush=True)
            status, result = request('POST', '/importation', {
                'filename': path.name, 'csv': path.read_text(encoding='utf-8-sig')})
            self.assertEqual(status, 200, '{} : {}'.format(path.name, result))
            self.assertEqual(result['status'], 'imported')
            self.assertEqual(result['filename'], path.name)
            self.assertTrue(result['import_id'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
