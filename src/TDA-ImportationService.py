"""Reception et traitement d'un CSV ; ne contient aucun serveur HTTP."""
import csv
import io
import os
from pathlib import Path
from uuid import uuid4

MAX_BODY_BYTES = 5 * 1024 * 1024
IMPORT_ROOT = Path('/external/dur/tda-import')


class ImportFailed(Exception):
    def __init__(self, import_id, destination, table):
        super().__init__('Echec de l\'integration')
        self.import_id = import_id
        self.destination = destination
        self.table = table


class ArchiveFailed(Exception):
    def __init__(self, import_id, destination, table, record_count):
        super().__init__('Integration terminee, archivage echoue ; ne pas relancer automatiquement')
        self.import_id = import_id
        self.destination = destination
        self.table = table
        self.record_count = record_count


def receive_and_import(filename, content, runner, root=IMPORT_ROOT):
    """Validate, persist and import one known CSV; runner is the IRIS import module."""
    if not isinstance(filename, str) or not isinstance(content, str):
        raise ValueError('filename et csv doivent etre des chaines')
    _, _, _, mapping = runner._settings()
    if filename not in mapping:
        raise ValueError('Nom de fichier inconnu dans le mapping')
    if len(content.encode('utf-8')) > MAX_BODY_BYTES:
        raise ValueError('CSV trop volumineux')
    try:
        headers = next(csv.reader(io.StringIO(content.lstrip('\ufeff'), newline=''), strict=True))
    except (StopIteration, csv.Error):
        raise ValueError('En-tete CSV invalide ou absent') from None
    config = mapping[filename]
    required = {config['key_source']} | {c['source']['value'] for c in config['columns']}
    missing = required - set(headers)
    if missing:
        raise ValueError('Colonnes CSV manquantes : ' + ', '.join(sorted(missing)))

    root = Path(root)
    incoming, archived, error = (root / name for name in ('incoming', 'archived', 'error'))
    for directory in (incoming, archived, error):
        directory.mkdir(parents=True, exist_ok=True)
    import_id = uuid4().hex
    # Le nom fourni ne sert jamais de chemin : l'identifiant est genere par le serveur.
    path = incoming / (import_id + '.csv')
    with path.open('x', encoding='utf-8', newline='') as stream:
        stream.write(content.lstrip('\ufeff'))
    try:
        record_count = runner.run_received(filename, path, import_id)
    except Exception as exc:
        destination = error / path.name
        try:
            os.replace(path, destination)
        except OSError:
            destination = path
        raise ImportFailed(import_id, str(destination), config['table']) from exc
    destination = archived / path.name
    try:
        os.replace(path, destination)
    except OSError as exc:
        raise ArchiveFailed(import_id, str(path), config['table'], record_count) from exc
    return {'import_id': import_id, 'filename': filename, 'status': 'imported',
            '_table': config['table'], '_record_count': record_count}
