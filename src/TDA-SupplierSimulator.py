"""Standalone simulated supplier HTTP service; stores decisions in its own SQLite database."""
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import random
import re
import sqlite3

DATABASE = Path(os.environ.get('TDA_SIM_SUPPLIER_DB', '/external/dur/tda-sim-supplier/orders.sqlite'))
PORT = int(os.environ.get('TDA_SIM_SUPPLIER_PORT', '8090'))
MAX_BODY = 8192


def accept(data):
    if not isinstance(data, dict):
        raise ValueError('JSON object required')
    names = ('requestId', 'runId', 'supplierId', 'productId', 'unit')
    if any(not isinstance(data.get(name), str) or not data[name].strip() or len(data[name]) > 256 for name in names):
        raise ValueError('request, game, supplier, product and unit are required')
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', data['requestId']):
        raise ValueError('Invalid requestId')
    if any(isinstance(data.get(name), bool) for name in ('quantity', 'leadTime', 'sigmaHours', 'offsetHours')):
        raise ValueError('Invalid numeric input')
    quantity = Decimal(str(data.get('quantity')))
    lead = Decimal(str(data.get('leadTime')))
    if not quantity.is_finite() or quantity <= 0 or not lead.is_finite() or lead < 0:
        raise ValueError('Invalid quantity or lead time')
    unit = str(data.get('leadTimeUnit', '')).upper()
    if unit in ('DAY', 'DAYS'):
        lead_hours = lead * 24
    elif unit in ('HOUR', 'HOURS'):
        lead_hours = lead
    else:
        raise ValueError('Unsupported lead time unit')
    if lead_hours > Decimal(21600):
        raise ValueError('Lead time exceeds simulator limit')
    ordered = datetime.fromisoformat(data.get('orderedAt', ''))
    if ordered.tzinfo is not None or ordered.microsecond:
        raise ValueError('orderedAt must be simulated local time to the second')
    if ('sigmaHours' in data) == ('offsetHours' in data):
        raise ValueError('Provide exactly one of sigmaHours or offsetHours')
    parameter = Decimal(str(data.get('sigmaHours', data.get('offsetHours'))))
    if not parameter.is_finite() or abs(parameter) > Decimal(21600) or ('sigmaHours' in data and parameter < 0):
        raise ValueError('Invalid delay variation')
    canonical = json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DATABASE, timeout=15, isolation_level=None) as db:
        db.execute('CREATE TABLE IF NOT EXISTS supplier_requests (request_id TEXT PRIMARY KEY, payload TEXT NOT NULL, result TEXT NOT NULL)')
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT payload,result FROM supplier_requests WHERE request_id=?', (data['requestId'],)).fetchone()
        if row:
            db.execute('COMMIT')
            if row[0] != canonical:
                return 409, {'error': 'requestId already used with different content'}
            result = json.loads(row[1])
            result['duplicate'] = True
            return 200, result
        offset = int(parameter) if 'offsetHours' in data else round(random.gauss(0, float(parameter)))
        if 'offsetHours' in data and parameter != offset:
            db.execute('ROLLBACK')
            raise ValueError('offsetHours must be an integer')
        offset = max(offset, -int(lead_hours))
        arrival = ordered + timedelta(hours=float(lead_hours + offset))
        result = {'requestId': data['requestId'], 'accepted': True,
                  'arrivalAt': arrival.strftime('%Y-%m-%d %H:%M:%S'),
                  'offsetHours': offset, 'duplicate': False}
        db.execute('INSERT INTO supplier_requests (request_id,payload,result) VALUES (?,?,?)',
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
        if self.path != '/SIM/supplier-orders':
            return self.respond(404, {'error': 'Not found'})
        try:
            length = int(self.headers.get('Content-Length', '-1'))
            if length < 0 or length > MAX_BODY:
                return self.respond(413, {'error': 'Invalid body size'})
            data = json.loads(self.rfile.read(length).decode('utf-8'))
            status, result = accept(data)
            return self.respond(status, result)
        except (ValueError, TypeError, InvalidOperation, OverflowError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            return self.respond(400, {'error': str(exc)})
        except sqlite3.Error:
            return self.respond(500, {'error': 'Supplier state unavailable'})


if __name__ == '__main__':
    ThreadingHTTPServer(('0.0.0.0', PORT), Handler).serve_forever()
