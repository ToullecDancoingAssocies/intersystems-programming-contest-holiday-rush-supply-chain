"""Record and dispatch carrier requests without claiming any physical pickup."""
from datetime import datetime, time as day_time, timedelta
from decimal import Decimal, InvalidOperation
import json
import os
import re
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import uuid
import iris

URL = os.environ.get('TDA_SIM_CARRIER_URL', 'http://sim-carrier:8091/SIM/pickup-requests')
LEASE_SECONDS = 30


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


def lock(run_id):
    query('UPDATE SC_Data.TDAGameRun SET GameID=GameID WHERE ID=?', run_id)


def schedule(run_id, body):
    try:
        data = json.loads(body)
        if not isinstance(data, dict):
            raise ValueError('JSON object required')
        request_id, carrier = data.get('requestId'), data.get('carrierId')
        if not isinstance(request_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', request_id):
            raise ValueError('Invalid requestId')
        if not isinstance(carrier, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', carrier):
            raise ValueError('Invalid carrierId')
        trigger = data.get('trigger')
        if trigger not in ('MANUAL', 'AUTOMATIC'):
            raise ValueError('trigger must be MANUAL or AUTOMATIC')
        visit_type = data.get('visitType', 'STANDARD')
        if visit_type != 'STANDARD':
            return {'http_status': 409, 'error': 'Oversized visits require the package workflow'}
        event_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-carrier-request:' + run_id + ':' + request_id).hex
        request_data = {'requestId': request_id, 'carrierId': carrier, 'trigger': trigger, 'visitType': visit_type}
        iris.sql.exec('START TRANSACTION')
        try:
            lock(run_id)
            existing = query("SELECT Payload FROM SC_Data.TDASimulationEvent WHERE ID=? AND RunID=? AND EventType='CARRIER_REQUEST'", event_id, run_id)
            if existing:
                previous = json.loads(str(existing[0][0]))
                iris.sql.exec('COMMIT')
                if previous.get('request') != request_data:
                    return {'http_status': 409, 'error': 'requestId already used with different content'}
                return {'http_status': 200, 'eventId': event_id, 'duplicate': True}
            runs = query('SELECT StartedEpoch,DurationSeconds,HourSeconds,SettingsSnapshot FROM SC_Data.TDAGameRun WHERE ID=?', run_id)
            if not runs:
                iris.sql.exec('ROLLBACK')
                return {'http_status': 404, 'error': 'Game run not found'}
            start, duration, speed, snapshot = runs[0]
            start, duration, speed = float(start), float(duration), float(speed)
            now = time.time()
            if not start <= now <= start + duration:
                iris.sql.exec('ROLLBACK')
                return {'http_status': 409, 'error': 'Game is not active'}
            if not query('SELECT uid FROM SC_Data.Carrier WHERE uid=?', carrier):
                raise ValueError('Unknown carrier')
            simulated = datetime.fromtimestamp(start) + timedelta(hours=(now-start)/speed)
            if trigger == 'MANUAL' and (simulated.weekday() >= 5 or not day_time(9) <= simulated.time() < day_time(14)):
                iris.sql.exec('ROLLBACK')
                return {'http_status': 409, 'error': 'Manual pickup requests require Sam and the carrier to be available'}
            if not snapshot:
                iris.sql.exec('ROLLBACK')
                return {'http_status': 409, 'error': 'Game has no settings snapshot'}
            settings = json.loads(str(snapshot))['settings']
            capacity = Decimal(str(settings['PICKUP_CAPACITY_KG']['value']))
            cost = Decimal(str(settings['PICKUP_COST']['value']))
            if not capacity.is_finite() or capacity <= 0 or not cost.is_finite() or cost < 0:
                raise ValueError('Invalid carrier capacity or cost')
            requested_at = simulated.strftime('%Y-%m-%d %H:%M:%S')
            sim_request = {'requestId': event_id, 'runId': run_id, 'carrierId': carrier,
                           'trigger': trigger, 'visitType': visit_type, 'requestedAt': requested_at}
            payload = {'request': request_data, 'simRequest': sim_request,
                       'capacityKg': str(capacity), 'visitCost': str(cost), 'currency': 'USD'}
            query('INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES (?,?,?,CAST(? AS TIMESTAMP),?,?)',
                  event_id, run_id, 'CARRIER_REQUEST', requested_at, 'PENDING', json.dumps(payload, separators=(',', ':')))
            iris.sql.exec('COMMIT')
            return {'http_status': 201, 'eventId': event_id, 'status': 'PENDING', 'duplicate': False, 'carrierContacted': False}
        except Exception:
            iris.sql.exec('ROLLBACK')
            raise
    except (ValueError, KeyError, TypeError, InvalidOperation, OverflowError, json.JSONDecodeError) as exc:
        return {'http_status': 400, 'error': str(exc)}


def save(event_id, status, payload):
    query('UPDATE SC_Data.TDASimulationEvent SET Status=?,Payload=? WHERE ID=?', status, json.dumps(payload, separators=(',', ':')), event_id)


def claim(run_id):
    iris.sql.exec('START TRANSACTION')
    try:
        lock(run_id)
        runs = query('SELECT StartedEpoch,DurationSeconds FROM SC_Data.TDAGameRun WHERE ID=?', run_id)
        if not runs:
            iris.sql.exec('ROLLBACK')
            return None, {'http_status': 404, 'error': 'Game run not found'}
        start, duration = map(float, runs[0])
        now = time.time()
        if not start <= now <= start + duration:
            iris.sql.exec('ROLLBACK')
            return None, {'http_status': 409, 'error': 'Game is not active'}
        rows = query("SELECT ID,Payload,Status FROM SC_Data.TDASimulationEvent WHERE RunID=? AND EventType='CARRIER_REQUEST' AND Status IN ('PENDING','DISPATCHING') ORDER BY ScheduledAt,ID", run_id)
        for event_id, raw, status in rows:
            payload = json.loads(str(raw))
            if status == 'DISPATCHING' and now - float(payload.get('claimEpoch', now)) < LEASE_SECONDS:
                continue
            payload['claimToken'] = uuid.uuid4().hex
            payload['claimEpoch'] = now
            save(event_id, 'DISPATCHING', payload)
            iris.sql.exec('COMMIT')
            return (str(event_id), payload), None
        iris.sql.exec('COMMIT')
        return None, {'http_status': 200, 'processed': 0}
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise


def fail(run_id, event_id, token, permanent):
    iris.sql.exec('START TRANSACTION')
    try:
        lock(run_id)
        rows = query('SELECT Payload,Status FROM SC_Data.TDASimulationEvent WHERE ID=? AND RunID=?', event_id, run_id)
        if rows:
            payload, status = json.loads(str(rows[0][0])), rows[0][1]
            if status == 'DISPATCHING' and payload.get('claimToken') == token:
                save(event_id, 'FAILED' if permanent else 'PENDING', payload)
                if permanent:
                    query("INSERT INTO SC_Data.TDAAlert (ID,AlertType,ProductID,Message,CreatedAt) VALUES (?,?,NULL,?,CURRENT_TIMESTAMP)",
                          uuid.uuid4().hex, 'CARRIER_REQUEST_FAILED', 'Carrier simulator rejected pickup request ' + event_id + '.')
        iris.sql.exec('COMMIT')
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise


def dispatch(run_id):
    claimed, response = claim(run_id)
    if response is not None:
        return response
    event_id, payload = claimed
    token = payload['claimToken']
    request = Request(URL, data=json.dumps(payload['simRequest']).encode('utf-8'), headers={'Content-Type': 'application/json'}, method='POST')
    try:
        with urlopen(request, timeout=10) as result:
            carrier = json.load(result)
        if carrier.get('requestId') != event_id or carrier.get('accepted') is not True:
            raise ValueError('Invalid carrier response')
        arrival = datetime.fromisoformat(carrier['arrivalAt'])
        if arrival.tzinfo is not None or arrival < datetime.fromisoformat(payload['simRequest']['requestedAt']):
            raise ValueError('Invalid carrier arrival')
    except HTTPError as exc:
        permanent = 400 <= exc.code < 500
        fail(run_id, event_id, token, permanent)
        return {'http_status': 409 if permanent else 503, 'error': 'Carrier simulator rejected or could not process the request'}
    except (URLError, TimeoutError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        fail(run_id, event_id, token, False)
        return {'http_status': 503, 'error': 'Carrier simulator unavailable or returned an invalid response'}
    iris.sql.exec('START TRANSACTION')
    try:
        lock(run_id)
        rows = query('SELECT Payload,Status FROM SC_Data.TDASimulationEvent WHERE ID=? AND RunID=?', event_id, run_id)
        current, status = json.loads(str(rows[0][0])), rows[0][1]
        if status != 'DISPATCHING' or current.get('claimToken') != token:
            iris.sql.exec('ROLLBACK')
            return {'http_status': 409, 'error': 'Dispatch claim has changed'}
        current['carrierResult'] = carrier
        visit_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-carrier-visit:' + event_id).hex
        start, speed = query('SELECT StartedEpoch,HourSeconds FROM SC_Data.TDAGameRun WHERE ID=?', run_id)[0]
        planned_at = datetime.fromtimestamp(float(start)) + timedelta(hours=(time.time()-float(start))/float(speed))
        visit = json.dumps({'requestEventId': event_id, 'carrierId': current['request']['carrierId'],
                            'plannedAt': planned_at.strftime('%Y-%m-%d %H:%M:%S.%f'),
                            'visitType': current['request']['visitType'], 'capacityKg': current['capacityKg'],
                            'visitCost': current['visitCost'], 'currency': current['currency'], 'carrierResult': carrier,
                            'oversizedPackageId': current.get('oversizedPackageId')}, separators=(',', ':'))
        query('INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES (?,?,?,CAST(? AS TIMESTAMP),?,?)',
              visit_id, run_id, 'CARRIER_VISIT', arrival.strftime('%Y-%m-%d %H:%M:%S'), 'PENDING', visit)
        save(event_id, 'COMPLETED', current)
        iris.sql.exec('COMMIT')
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise
    return {'http_status': 200, 'processed': 1, 'eventId': event_id, 'visitEventId': visit_id,
            'arrivalAt': arrival.strftime('%Y-%m-%d %H:%M:%S')}


def arrive(run_id):
    """Record an actual carrier visit; package handover remains a separate step."""
    iris.sql.exec('START TRANSACTION')
    try:
        lock(run_id)
        runs = query('SELECT StartedEpoch,DurationSeconds,HourSeconds FROM SC_Data.TDAGameRun WHERE ID=?', run_id)
        if not runs:
            iris.sql.exec('ROLLBACK')
            return {'http_status': 404, 'error': 'Game run not found'}
        start, duration, speed = map(float, runs[0])
        now = time.time()
        if not start <= now <= start + duration:
            iris.sql.exec('ROLLBACK')
            return {'http_status': 409, 'error': 'Game is not active'}
        simulated_now = datetime.fromtimestamp(start) + timedelta(hours=(now-start)/speed)
        rows = query("SELECT ID,Payload,CAST(ScheduledAt AS VARCHAR(32)) FROM SC_Data.TDASimulationEvent WHERE RunID=? AND EventType='CARRIER_VISIT' AND Status='PENDING' AND ScheduledAt<=CAST(? AS TIMESTAMP) ORDER BY ScheduledAt,ID",
                     run_id, simulated_now.strftime('%Y-%m-%d %H:%M:%S'))
        if not rows:
            iris.sql.exec('COMMIT')
            return {'http_status': 200, 'processed': 0}
        event_id, raw, arrival = rows[0]
        payload = json.loads(str(raw))
        requests = query("SELECT Payload FROM SC_Data.TDASimulationEvent WHERE ID=? AND RunID=? AND EventType='CARRIER_REQUEST'", payload['requestEventId'], run_id)
        if not requests:
            raise ValueError('Carrier visit has no request')
        requested = datetime.fromisoformat(json.loads(str(requests[0][0]))['simRequest']['requestedAt'])
        if datetime.fromisoformat(str(arrival)) < requested:
            raise ValueError('Carrier arrival precedes its request')
        cost = Decimal(str(payload['visitCost']))
        if not cost.is_finite() or cost < 0:
            raise ValueError('Invalid visit cost')
        payload['actualArrival'] = str(arrival)
        payload['costIncurred'] = str(cost)
        payload['handoverProcessed'] = False
        save(event_id, 'ARRIVED', payload)
        iris.sql.exec('COMMIT')
        return {'http_status': 200, 'processed': 1, 'visitEventId': event_id,
                'arrivedAt': str(arrival), 'costIncurred': str(cost), 'currency': payload['currency'],
                'handoverProcessed': False}
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise


def daily_warning(run_id, work_date):
    """Record the 14:00 decision once, using only visits known at that time."""
    try:
        day = datetime.strptime(work_date, '%Y-%m-%d').date()
        if day.isoformat() != work_date or day.weekday() >= 5:
            raise ValueError('A working date in YYYY-MM-DD format is required')
    except (TypeError, ValueError):
        return {'http_status': 400, 'error': 'A working date in YYYY-MM-DD format is required'}
    deadline = datetime.combine(day, day_time(14))
    next_day = datetime.combine(day + timedelta(days=1), day_time.min)
    marker = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-carrier-warning:' + run_id + ':' + work_date).hex
    iris.sql.exec('START TRANSACTION')
    try:
        lock(run_id)
        runs = query('SELECT StartedEpoch,DurationSeconds,HourSeconds FROM SC_Data.TDAGameRun WHERE ID=?', run_id)
        if not runs:
            iris.sql.exec('ROLLBACK')
            return {'http_status': 404, 'error': 'Game run not found'}
        start, duration, speed = map(float, runs[0])
        now = time.time()
        started = datetime.fromtimestamp(start)
        current = started + timedelta(hours=(min(now, start + duration)-start)/speed)
        if now < start or not started <= deadline <= current:
            iris.sql.exec('ROLLBACK')
            return {'http_status': 409, 'error': 'The game has not reached this warning time'}
        previous = query("SELECT Payload FROM SC_Data.TDASimulationEvent WHERE ID=? AND RunID=? AND EventType='CARRIER_DAILY_CHECK'", marker, run_id)
        if previous:
            result = json.loads(str(previous[0][0]))
            iris.sql.exec('COMMIT')
            return {'http_status': 200, 'duplicate': True, 'alertCreated': result['alertCreated']}
        visits = query("SELECT Payload FROM SC_Data.TDASimulationEvent WHERE RunID=? AND EventType='CARRIER_VISIT' AND Status IN ('PENDING','ARRIVED') AND ScheduledAt>=CAST(? AS TIMESTAMP) AND ScheduledAt<CAST(? AS TIMESTAMP)", run_id, day.isoformat() + ' 00:00:00', next_day.strftime('%Y-%m-%d %H:%M:%S'))
        planned = False
        for (raw,) in visits:
            visit = json.loads(str(raw))
            if not visit.get('plannedAt'):
                iris.sql.exec('ROLLBACK')
                return {'http_status': 409, 'error': 'A carrier visit lacks its planning time; the daily check requires recovery'}
            if datetime.fromisoformat(visit['plannedAt']) <= deadline:
                planned = True
                break
        alert_id = None
        if not planned:
            alert_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-carrier-warning-alert:' + run_id + ':' + work_date).hex
            query("INSERT INTO SC_Data.TDAAlert (ID,AlertType,ProductID,Message,CreatedAt) VALUES (?,?,NULL,?,CURRENT_TIMESTAMP)", alert_id, 'CARRIER_NO_VISIT', 'No carrier visit was planned or made on ' + work_date + ' at 14:00 simulated time (game ' + run_id + ').')
        payload = json.dumps({'alertCreated': not planned, 'alertId': alert_id}, separators=(',', ':'))
        query('INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES (?,?,?,CAST(? AS TIMESTAMP),?,?)', marker, run_id, 'CARRIER_DAILY_CHECK', deadline.strftime('%Y-%m-%d %H:%M:%S'), 'COMPLETED', payload)
        iris.sql.exec('COMMIT')
        return {'http_status': 200, 'duplicate': False, 'alertCreated': not planned}
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise
