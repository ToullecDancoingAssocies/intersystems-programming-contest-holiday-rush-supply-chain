"""Tests d'integration REST opt-in. Ils modifient la base en mode import."""
import json
import os
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE_URL = os.environ.get('TDA_TEST_BASE_URL', 'http://localhost:54774/api/compass/v1').rstrip('/')
TOKEN = os.environ.get('TDA_TEST_ACCESS_TOKEN', '')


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


if __name__ == '__main__':
    unittest.main(verbosity=2)
