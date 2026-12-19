"""Persist work requests without claiming physical work has been performed."""
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
import json
import re
import time
import uuid
import iris


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


def list_tasks(run_id):
    if not query('SELECT ID FROM SC_Data.TDAGameRun WHERE ID=?', run_id):
        return {'http_status': 404, 'error': 'Game run not found'}
    rows = query('SELECT ID,TaskType,SourceID,WeightKg,CompletedKg,Status,CAST(CreatedAt AS VARCHAR(32)) FROM SC_Data.TDAWarehouseTask WHERE RunID=? ORDER BY CreatedAt,ID', run_id)
    return {'http_status': 200, 'runId': run_id, 'tasks': [{'taskId': row[0], 'type': row[1], 'sourceId': row[2],
            'weightKg': str(row[3]), 'completedKg': str(row[4]), 'status': row[5], 'createdAt': str(row[6])} for row in rows]}


def create(run_id, body):
    try:
        data = json.loads(body)
        if not isinstance(data, dict):
            raise ValueError('JSON object required')
        request_id, task_type, source = data.get('requestId'), data.get('type'), data.get('sourceId')
        if not isinstance(request_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', request_id):
            raise ValueError('Invalid requestId')
        if task_type not in ('PREPARATION', 'RECEIVING', 'ENV_INSPECTION'):
            raise ValueError('Unsupported task type')
        if not isinstance(source, str) or not source or len(source) > 256:
            raise ValueError('Invalid sourceId')
        if isinstance(data.get('weightKg'), bool):
            raise ValueError('Invalid weight')
        weight = Decimal(str(data.get('weightKg')))
        if not weight.is_finite() or weight <= 0 or weight >= Decimal('1000000000000000') or weight.as_tuple().exponent < -3:
            raise ValueError('weightKg must be positive with at most three decimal places')
        uid = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-warehouse-task:' + run_id + ':' + request_id).hex
        iris.sql.exec('START TRANSACTION')
        try:
            query('UPDATE SC_Data.TDAGameRun SET GameID=GameID WHERE ID=?', run_id)
            existing = query('SELECT TaskType,SourceID,WeightKg,Status FROM SC_Data.TDAWarehouseTask WHERE ID=? AND RunID=?', uid, run_id)
            if existing:
                previous = existing[0]
                iris.sql.exec('COMMIT')
                if previous[0] != task_type or previous[1] != source or Decimal(str(previous[2])) != weight:
                    return {'http_status': 409, 'error': 'requestId already used with different content'}
                return {'http_status': 200, 'taskId': uid, 'status': previous[3], 'duplicate': True}
            if query('SELECT ID FROM SC_Data.TDAWarehouseTask WHERE RunID=? AND TaskType=? AND SourceID=?', run_id, task_type, source):
                iris.sql.exec('ROLLBACK')
                return {'http_status': 409, 'error': 'A task already exists for this source'}
            run = query('SELECT StartedEpoch,DurationSeconds,HourSeconds FROM SC_Data.TDAGameRun WHERE ID=?', run_id)
            if not run:
                iris.sql.exec('ROLLBACK')
                return {'http_status': 404, 'error': 'Game run not found'}
            start, duration, speed = map(float, run[0])
            now = time.time()
            if not start <= now <= start + duration:
                iris.sql.exec('ROLLBACK')
                return {'http_status': 409, 'error': 'Game is not active'}
            if task_type == 'PREPARATION':
                valid = query('SELECT ID FROM SC_Data.TDAGameOrder WHERE ID=? AND RunID=?', source, run_id)
            else:
                expected = 'RECEIVING_WAIT' if task_type == 'RECEIVING' else 'ENVIRONMENT_INSPECTION'
                valid = query('SELECT ID FROM SC_Data.TDASimulationEvent WHERE ID=? AND RunID=? AND EventType=? AND Status=?', source, run_id, expected, 'PENDING')
            if not valid:
                iris.sql.exec('ROLLBACK')
                return {'http_status': 400, 'error': 'Source does not match the game or task type'}
            stamp = (datetime.fromtimestamp(start) + timedelta(hours=(now-start)/speed)).strftime('%Y-%m-%d %H:%M:%S.%f')
            query('INSERT INTO SC_Data.TDAWarehouseTask (ID,RunID,RequestID,TaskType,SourceID,WeightKg,CompletedKg,ProgressFine,Status,CreatedAt) VALUES (?,?,?,?,?,?,0,0,?,CAST(? AS TIMESTAMP))',
                  uid, run_id, request_id, task_type, source, str(weight), 'WAITING', stamp)
            iris.sql.exec('COMMIT')
        except Exception:
            iris.sql.exec('ROLLBACK')
            raise
        return {'http_status': 201, 'taskId': uid, 'status': 'WAITING', 'duplicate': False, 'workStarted': False}
    except (ValueError, KeyError, TypeError, InvalidOperation, OverflowError, json.JSONDecodeError) as exc:
        return {'http_status': 400, 'error': str(exc)}
