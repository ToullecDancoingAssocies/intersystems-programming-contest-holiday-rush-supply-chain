"""Pont entre le point d'entree REST IRIS et le service d'import."""
import importlib.util
import json
import logging
import os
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

    # Ce verrou est configure cote serveur, jamais dans le JSON du client.
    if os.environ.get('TDA_IMPORT_SCHEMA_REVIEWED') != '1':
        return response(503, error='Import desactive : schema et mapping a valider')

    service = _load('tda_import_service', 'TDA-ImportationService.py')
    try:
        content = _read_stream(stream)
        runner = _load('tda_import_runner', 'TDA-ImportationRunner.py')
        result = service.receive_and_import(filename, content, runner, schema_reviewed=True)
        return response(200, **result)
    except ValueError as exc:
        return response(400, error=str(exc))
    except service.ImportFailed as exc:
        logging.exception('Echec de l\'import %s', exc.import_id)
        return response(500, error='Echec de l\'import ; verifier le journal', import_id=exc.import_id)
    except service.ArchiveFailed as exc:
        logging.exception('Echec d\'archivage %s apres import', exc.import_id)
        return response(500, error='Import termine mais archivage echoue ; ne pas relancer', import_id=exc.import_id)
    except Exception:
        logging.exception('Erreur interne pendant l\'import')
        return response(500, error='Erreur interne d\'importation')
