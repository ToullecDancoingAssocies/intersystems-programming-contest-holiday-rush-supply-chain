"""Standalone simulated carrier; stores request outcomes in its own SQLite database."""
from datetime import datetime
from decimal import InvalidOperation
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import random
import re
import sqlite3

DATABASE = Path(os.environ.get('TDA_SIM_CARRIER_DB', '/external/dur/tda-sim-carrier/requests.sqlite'))
PORT = int(os.environ.get('TDA_SIM_CARRIER_PORT', '8091'))
spec = importlib.util.spec_from_file_location('tda_warehouse_rules', Path(__file__).with_name('TDA-WarehouseRules.py'))
rules = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rules)


def accept(data):
    if not isinstance(data, dict):
        raise ValueError('JSON object required')
    for field in ('requestId', 'runId', 'carrierId'):
        if not isinstance(data.get(field), str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', data[field]):
            raise ValueError('Invalid ' + field)
    if data.get('trigger') not in ('AUTOMATIC', 'MANUAL') or data.get('visitType') not in ('STANDARD', 'OVERSIZED'):
        raise ValueError('Invalid trigger or visit type')
    requested = datetime.fromisoformat(data.get('requestedAt', ''))
    if requested.tzinfo is not None or requested.microsecond:
        raise ValueError('requestedAt must be simulated local time to the second')
    if data['trigger'] == 'MANUAL' and (requested.weekday() >= 5 or requested.hour < 9 or requested.time().strftime('%H:%M:%S') > '16:30:00'):
        raise ValueError('Manual requests outside operating hours are not defined')
    delays = data.get('delaysSeconds')
    if delays is not None and (not isinstance(delays, list) or not 1 <= len(delays) <= 100):
        raise ValueError('delaysSeconds must be a non-empty list of at most 100 values')
    canonical = json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DATABASE, timeout=15, isolation_level=None) as db:
        db.execute('CREATE TABLE IF NOT EXISTS carrier_requests (request_id TEXT PRIMARY KEY, payload TEXT NOT NULL, result TEXT NOT NULL)')
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT payload,result FROM carrier_requests WHERE request_id=?', (data['requestId'],)).fetchone()
        if row:
            db.execute('COMMIT')
            if row[0] != canonical:
                return 409, {'error': 'requestId already used with different content'}
            result = json.loads(row[1])
            result['duplicate'] = True
            return 200, result
        if delays is None:
            def random_delays():
                while True:
                    yield random.randint(3600, 10800)
            delays = random_delays()
        arrival, missed = rules.carrier_arrival(requested, delays)
        result = {'requestId': data['requestId'], 'accepted': True,
                  'arrivalAt': arrival.strftime('%Y-%m-%d %H:%M:%S'),
                  'missedDates': [day.isoformat() for day in missed],
                  'visitType': data['visitType'], 'duplicate': False}
        db.execute('INSERT INTO carrier_requests (request_id,payload,result) VALUES (?,?,?)',
                   (data['requestId'], canonical, json.dumps(result, separators=(',', ':'))))
        db.execute('COMMIT')
    return 201, result


class Handler(BaseHTTPRequestHandler):
    def respond(self, status, result):
        body = json.dumps(result, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.respond(200, {'status': 'ready'}) if self.path == '/health' else self.respond(404, {'error': 'Not found'})

    def do_POST(self):
        if self.path != '/SIM/pickup-requests':
            return self.respond(404, {'error': 'Not found'})
        try:
            length = int(self.headers.get('Content-Length', '-1'))
            if length < 0 or length > 8192:
                return self.respond(413, {'error': 'Invalid body size'})
            status, result = accept(json.loads(self.rfile.read(length).decode('utf-8')))
            return self.respond(status, result)
        except (ValueError, TypeError, InvalidOperation, OverflowError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            return self.respond(400, {'error': str(exc)})
        except sqlite3.Error:
            return self.respond(500, {'error': 'Carrier state unavailable'})


if __name__ == '__main__':
    ThreadingHTTPServer(('0.0.0.0', PORT), Handler).serve_forever()
