"""Pont entre le point d'entree REST IRIS et le service d'import."""
import importlib.util
import json
import logging
from pathlib import Path

_HERE = Path(__file__).resolve().parent


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, _HERE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _read_stream(stream):
    parts = []
    while not stream.AtEnd:
        part = stream.Read()
        if not part:
            break
        parts.append(part)
    return ''.join(parts)


def handle(filename, stream):
    def response(code, **fields):
        return json.dumps({'http_status': code, **fields}, ensure_ascii=False)

    service = _load('tda_import_service', 'TDA-ImportationService.py')
    table = None
    try:
        content = _read_stream(stream)
        runner = _load('tda_import_runner', 'TDA-ImportationRunner.py')
        table = runner._settings()[3].get(filename, {}).get('table')
        result = service.receive_and_import(filename, content, runner)
        return response(200, **result)
    except ValueError as exc:
        return response(400, error=str(exc), _table=table, _record_count=0,
                        _integration_status='failed')
    except service.ImportFailed as exc:
        logging.exception('Echec de l\'import %s', exc.import_id)
        return response(500, error='Echec de l\'import ; verifier le journal', import_id=exc.import_id,
                        _table=exc.table, _record_count=0, _integration_status='failed')
    except service.ArchiveFailed as exc:
        logging.exception('Echec d\'archivage %s apres import', exc.import_id)
        return response(500, error='Import termine mais archivage echoue ; ne pas relancer', import_id=exc.import_id,
                        _table=exc.table, _record_count=exc.record_count, _integration_status='imported_archive_failed')
    except Exception:
        logging.exception('Erreur interne pendant l\'import')
        return response(500, error='Erreur interne d\'importation')
