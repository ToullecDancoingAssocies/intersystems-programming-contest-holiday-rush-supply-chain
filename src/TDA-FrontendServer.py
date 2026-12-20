"""Serve the local Sam interface and relay only its same-origin Compass API."""
import argparse
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import threading
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / 'external' / 'tda-front-build'
ASSETS = {'/': ('TDA-Sam.html', 'text/html; charset=utf-8'), '/TDA-Sam.css': ('TDA-Sam.css', 'text/css; charset=utf-8'), '/TDA-Sam.js': ('TDA-Sam.js', 'text/javascript; charset=utf-8')}
MAX_BODY = 5 * 1024 * 1024
SCENARIOS = {'quick': 'TDA-quick.game', 'easy': 'TDA-easy.game', 'hard': 'TDA-hard.game', 'catastrophic': 'TDA-catastrophic.game'}


class GameManager:
    def __init__(self):
        self.lock = threading.Lock()
        self.process = None
        self.lines = deque(maxlen=80)
        self.run_id = None
        self.scenario = None
        self.owner = None

    def start(self, scenario, username, password, upstream):
        with self.lock:
            if self.process is not None and self.process.poll() is None:
                return False
            env = dict(os.environ, TDA_TEST_PASSWORD=password)
            args = [sys.executable, '-u', str(ROOT / 'src' / 'TDA-SimulationEngine.py'),
                    str(ROOT / 'games' / SCENARIOS[scenario]), '--base-url', upstream + '/api/compass/v1', '--user', username]
            flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            self.process = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                            text=True, encoding='utf-8', errors='replace', env=env, creationflags=flags)
            self.lines.clear()
            self.run_id = None
            self.scenario = scenario
            self.owner = username
            threading.Thread(target=self._collect, args=(self.process,), daemon=True).start()
            return True

    def _collect(self, process):
        for line in process.stdout:
            with self.lock:
                if self.process is not process:
                    break
                self.lines.append(line.rstrip())
                match = re.search(r'runId=([0-9a-f]{32})', line)
                if match:
                    self.run_id = match.group(1)
        process.wait()

    def status(self, requester):
        with self.lock:
            code = self.process.poll() if self.process else None
            if self.owner is not None and requester != self.owner:
                return {'running': self.process is not None and code is None, 'scenario': None, 'runId': None, 'exitCode': None, 'log': []}
            return {'running': self.process is not None and code is None, 'scenario': self.scenario,
                    'runId': self.run_id, 'exitCode': code, 'log': list(self.lines)}


GAME = GameManager()


class LocalHTTPServer(ThreadingHTTPServer):
    # Windows SO_REUSEADDR allows several listeners to bind the same address,
    # causing requests to reach an older server or a different game manager.
    allow_reuse_address = os.name != 'nt'

    def server_bind(self):
        if os.name == 'nt':
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class Handler(BaseHTTPRequestHandler):
    upstream = 'http://127.0.0.1:54774'

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        if self.path == '/local/game':
            return self.local_game()
        if self.path.startswith('/api/compass/v1/'):
            return self.proxy()
        asset = ASSETS.get(self.path)
        if not asset:
            return self.send_error(404)
        try:
            content = (BUILD / asset[0]).read_bytes()
        except OSError:
            return self.send_error(503, 'Interface has not been built')
        self.send_response(200)
        self.send_header('Content-Type', asset[1])
        self.send_header('Content-Length', str(len(content)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(content)

    def do_POST(self):
        if self.path == '/local/game':
            return self.local_game()
        self.proxy()

    def do_PUT(self):
        self.proxy()

    def send_json(self, status, data):
        content = json.dumps(data).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(content)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(content)

    def local_game(self):
        expected = 'http://127.0.0.1:' + str(self.server.server_port)
        if self.headers.get('Host') != '127.0.0.1:' + str(self.server.server_port):
            return self.send_json(403, {'error':'Invalid local host'})
        if self.command == 'POST' and (self.headers.get('Origin') != expected or self.headers.get_content_type() != 'application/json'):
            return self.send_json(403, {'error':'Invalid origin'})
        token = self.headers.get('Authorization', '')
        if not token.startswith('Bearer '):
            return self.send_json(401, {'error':'Sign in first'})
        try:
            with urlopen(Request(self.upstream + '/api/compass/v1/auth-check', headers={'Authorization': token}), timeout=10) as response:
                identity = json.load(response)
            if self.command == 'GET':
                return self.send_json(200, GAME.status(identity.get('user')))
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 2048:
                return self.send_json(400, {'error':'Invalid request size'})
            body = json.loads(self.rfile.read(length))
            scenario, username, password = body.get('scenario'), body.get('user'), body.get('password')
            if scenario not in SCENARIOS or not isinstance(username, str) or not isinstance(password, str) or not password or len(password) > 256 or identity.get('user') != username:
                return self.send_json(400, {'error':'Invalid scenario or credentials'})
            login = json.dumps({'user': username, 'password': password}).encode('utf-8')
            request = Request(self.upstream + '/api/compass/v1/login', data=login, headers={'Content-Type':'application/json'}, method='POST')
            with urlopen(request, timeout=10) as response:
                if response.status != 200:
                    return self.send_json(401, {'error':'Authentication failed'})
            if not GAME.start(scenario, username, password, self.upstream):
                return self.send_json(409, {'error':'A game is already running in this interface'})
            return self.send_json(202, GAME.status(username))
        except HTTPError as exc:
            return self.send_json(401 if exc.code in (401,403) else 502, {'error':'Authentication failed' if exc.code in (401,403) else 'Compass API unavailable'})
        except (URLError, OSError, ValueError, TypeError, json.JSONDecodeError):
            return self.send_json(502, {'error':'Could not start or read the game'})

    def proxy(self):
        path = unquote(urlsplit(self.path).path)
        if not path.startswith('/api/compass/v1/') or any(part in ('.', '..') for part in path.split('/')):
            return self.send_error(404)
        if self.command != 'GET':
            origin = self.headers.get('Origin')
            expected = 'http://127.0.0.1:' + str(self.server.server_port)
            if origin != expected or self.headers.get_content_type() != 'application/json':
                return self.send_error(403)
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if length < 0 or length > MAX_BODY:
                return self.send_error(413)
            body = self.rfile.read(length) if self.command != 'GET' else None
            headers = {'Accept': 'application/json'}
            if body is not None:
                headers['Content-Type'] = 'application/json'
            if self.headers.get('Authorization'):
                headers['Authorization'] = self.headers['Authorization']
            request = Request(self.upstream + self.path, data=body, headers=headers, method=self.command)
            try:
                response = urlopen(request, timeout=30)
            except HTTPError as exc:
                response = exc
            with response:
                content = response.read()
                self.send_response(response.status)
                self.send_header('Content-Type', response.headers.get('Content-Type', 'application/json'))
                self.send_header('Content-Length', str(len(content)))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                self.wfile.write(content)
        except (URLError, OSError, ValueError):
            self.send_error(502, 'Compass API unavailable')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8095)
    parser.add_argument('--upstream', default='http://127.0.0.1:54774')
    args = parser.parse_args()
    Handler.upstream = args.upstream.rstrip('/')
    server = LocalHTTPServer(('127.0.0.1', args.port), Handler)
    print('Sam interface: http://127.0.0.1:' + str(server.server_port), flush=True)
    server.serve_forever()
