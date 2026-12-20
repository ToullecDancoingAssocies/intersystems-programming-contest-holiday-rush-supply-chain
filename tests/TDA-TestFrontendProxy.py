"""Exercise the local frontend relay and real JWT login without reading alerts."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

BASE = os.environ.get('TDA_FRONTEND_URL', 'http://127.0.0.1:8095').rstrip('/')


def call(path, body=None, token=None, origin=BASE):
    headers = {'Origin': origin}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    payload = None
    if body is not None:
        headers['Content-Type'] = 'application/json'
        payload = json.dumps(body).encode()
    try:
        response = urlopen(Request(BASE + path, data=payload, headers=headers), timeout=30)
    except HTTPError as exc:
        response = exc
    with response:
        return response.status, response.read()


class FrontendProxyTests(unittest.TestCase):
    def test_static_assets_origin_and_real_jwt(self):
        status, html = call('/')
        self.assertEqual(status, 200)
        self.assertIn(b'TDA-Sam.js', html)
        self.assertEqual(call('/TDA-Sam.js')[0], 200)
        self.assertEqual(call('/api/compass/v1/login', {'user': 'TDA', 'password': 'TDA'}, origin='https://unrelated.example')[0], 403)
        status, body = call('/api/compass/v1/login', {'user': os.environ.get('TDA_TEST_USER', 'TDA'), 'password': os.environ.get('TDA_TEST_PASSWORD', 'TDA')})
        self.assertEqual(status, 200, body)
        login = json.loads(body)
        status, body = call('/local/game', token=login['access_token'])
        self.assertEqual(status, 200, body)
        self.assertIn('running', json.loads(body))
        status, body = call('/api/compass/v1/refresh', {'grant_type': 'refresh_token', 'refresh_token': login['refresh_token']})
        self.assertEqual(status, 200, body)
        fresh = json.loads(body)
        status, body = call('/api/compass/v1/history/2026/23', token=fresh['access_token'])
        self.assertEqual(status, 200, body)
        self.assertEqual(json.loads(body)['year'], 2026)

    def test_second_server_cannot_bind_same_port(self):
        from urllib.parse import urlsplit
        port = urlsplit(BASE).port
        server = Path(__file__).resolve().parents[1] / 'src' / 'TDA-FrontendServer.py'
        result = subprocess.run([sys.executable, str(server), '--port', str(port)],
                                capture_output=True, text=True, timeout=10)
        self.assertNotEqual(result.returncode, 0, 'A second server bound the same port')


if __name__ == '__main__':
    unittest.main()
