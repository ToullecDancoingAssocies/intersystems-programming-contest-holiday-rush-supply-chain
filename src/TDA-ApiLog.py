"""Transmission des evenements applicatifs a Seq."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


def log_request(method, endpoint, parameters, http_status, table, record_count, integration, user, query):
    event = {
        '@t': datetime.now(timezone.utc).isoformat(),
        '@mt': 'API {Method} {Endpoint} responded {HttpStatus}',
        '@l': 'Error' if int(http_status) >= 400 or integration in ('failed', 'imported_archive_failed') else 'Information',
        'Method': method,
        'Endpoint': endpoint,
        'HttpStatus': int(http_status),
        'User': user,
        'QueryString': query,
        'Parameters': {'filename': parameters} if endpoint == 'importation' else parameters,
    }
    if endpoint == 'importation':
        event.update(Table=table or None,
                     RecordCount=int(record_count) if str(record_count) else None,
                     IntegrationStatus=integration)

    line = json.dumps(event, ensure_ascii=False, separators=(',', ':'))
    url = os.environ.get('TDA_SEQ_URL', 'http://holiday-rush-seq-log:80').rstrip('/')
    request = Request(url + '/api/events/raw?clef', data=(line + '\n').encode('utf-8'),
                      headers={'Content-Type': 'application/vnd.serilog.clef'}, method='POST')
    try:
        with urlopen(request, timeout=1) as response:
            response.read()
    except (OSError, URLError) as exc:
        # Ne conserve ni l'evenement, ni les identifiants ou parametres de l'URL.
        try:
            target = urlsplit(url)
            log_dir = Path(os.environ.get('TDA_IMPORT_LOG_DIR', '/external/dur/tda-import-logs'))
            log_dir.mkdir(parents=True, exist_ok=True)
            diagnostic = {
                'timestamp': datetime.now(timezone.utc).isoformat(),
                'message': 'Envoi a Seq impossible',
                'scheme': target.scheme,
                'host': target.hostname,
                'port': target.port,
                'path': target.path + '/api/events/raw',
                'timeout_seconds': 1,
                'error_type': type(exc).__name__,
                'http_status': getattr(exc, 'code', None),
                'error_number': getattr(getattr(exc, 'reason', exc), 'errno', None),
            }
            with (log_dir / 'seq-unavailable.log').open('a', encoding='utf-8') as stream:
                stream.write(json.dumps(diagnostic, ensure_ascii=False) + '\n')
        except (OSError, ValueError):
            pass
