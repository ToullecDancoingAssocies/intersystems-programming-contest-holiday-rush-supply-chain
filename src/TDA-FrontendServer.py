"""Serve the local Sam interface and relay only its same-origin Compass API."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / 'external' / 'tda-front-build'
ASSETS = {'/': ('TDA-Sam.html', 'text/html; charset=utf-8'), '/TDA-Sam.css': ('TDA-Sam.css', 'text/css; charset=utf-8'), '/TDA-Sam.js': ('TDA-Sam.js', 'text/javascript; charset=utf-8')}
MAX_BODY = 5 * 1024 * 1024


class Handler(BaseHTTPRequestHandler):
    upstream = 'http://localhost:54880'

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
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
        self.proxy()

    def do_PUT(self):
        self.proxy()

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
    parser.add_argument('--upstream', default='http://localhost:54880')
    args = parser.parse_args()
    Handler.upstream = args.upstream.rstrip('/')
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    print('Sam interface: http://127.0.0.1:' + str(server.server_port), flush=True)
    server.serve_forever()
