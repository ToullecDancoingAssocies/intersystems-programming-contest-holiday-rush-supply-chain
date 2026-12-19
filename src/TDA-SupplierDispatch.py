"""Dispatch due SCO draft orders to the separate idempotent SIM supplier."""
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
import json
import os
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import uuid
import iris

URL = os.environ.get('TDA_SIM_SUPPLIER_URL', 'http://sim-supplier:8090/SIM/supplier-orders')
LEASE_SECONDS = 30


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


def _lock(run_id):
    query('UPDATE SC_Data.TDAGameRun SET GameID=GameID WHERE ID=?', run_id)


def _save(event_id, status, payload):
    query('UPDATE SC_Data.TDASimulationEvent SET Status=?,Payload=? WHERE ID=?', status,
          json.dumps(payload, ensure_ascii=False, separators=(',', ':')), event_id)


def _claim(run_id):
    iris.sql.exec('START TRANSACTION')
    try:
        _lock(run_id)
        rows = query('SELECT StartedEpoch,DurationSeconds,HourSeconds,SettingsSnapshot FROM SC_Data.TDAGameRun WHERE ID=?', run_id)
        if not rows:
            iris.sql.exec('ROLLBACK')
            return None, {'http_status': 404, 'error': 'Game run not found'}
        start, duration, speed, snapshot = rows[0]
        start, duration, speed = float(start), float(duration), float(speed)
        now = time.time()
        if not start <= now <= start + duration:
            iris.sql.exec('ROLLBACK')
            return None, {'http_status': 409, 'error': 'Game is not active'}
        simulated_now = datetime.fromtimestamp(start) + timedelta(hours=(now-start)/speed)
        due = query("SELECT ID,Payload,Status FROM SC_Data.TDASimulationEvent WHERE RunID=? AND EventType='SUPPLIER_ORDER' AND Status IN ('PENDING','DISPATCHING') AND ScheduledAt<=CAST(? AS TIMESTAMP) ORDER BY ScheduledAt,ID",
                    run_id, simulated_now.strftime('%Y-%m-%d %H:%M:%S'))
        chosen = None
        for event_id, raw, status in due:
            payload = json.loads(str(raw))
            if status == 'DISPATCHING' and now - float(payload.get('claimEpoch', now)) < LEASE_SECONDS:
                continue
            chosen = (str(event_id), payload)
            break
        if chosen is None:
            iris.sql.exec('COMMIT')
            return None, {'http_status': 200, 'processed': 0}
        if not snapshot:
            iris.sql.exec('ROLLBACK')
            return None, {'http_status': 409, 'error': 'Game has no settings snapshot'}
        value = json.loads(str(snapshot))['settings'].get('SUPPLIER_DELAY_SIGMA_HOURS', {}).get('value')
        if value is None:
            iris.sql.exec('ROLLBACK')
            return None, {'http_status': 409, 'error': 'Game snapshot has no supplier delay setting'}
        sigma = Decimal(str(value))
        if not sigma.is_finite() or not 0 <= sigma <= 21600:
            raise ValueError('Supplier delay variation is not configured')
        event_id, payload = chosen
        if 'simRequest' not in payload:
            order = payload['request']
            reference = payload['reference']
            payload['simRequest'] = {'requestId': event_id, 'runId': run_id, 'supplierId': order['supplierId'],
                                     'productId': order['productId'], 'unit': order['unit'],
                                     'quantity': order['quantity'], 'orderedAt': simulated_now.strftime('%Y-%m-%d %H:%M:%S'),
                                     'leadTime': reference['leadTime'], 'leadTimeUnit': reference['leadTimeUnit'],
                                     'sigmaHours': str(sigma)}
        payload['claimToken'] = uuid.uuid4().hex
        payload['claimEpoch'] = now
        _save(event_id, 'DISPATCHING', payload)
        iris.sql.exec('COMMIT')
        return (event_id, payload), None
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise


def _failure(run_id, event_id, claim_token, permanent):
    iris.sql.exec('START TRANSACTION')
    try:
        _lock(run_id)
        rows = query('SELECT Payload,Status FROM SC_Data.TDASimulationEvent WHERE ID=? AND RunID=?', event_id, run_id)
        if rows:
            payload, status = json.loads(str(rows[0][0])), rows[0][1]
            if status == 'DISPATCHING' and payload.get('claimToken') == claim_token:
                _save(event_id, 'FAILED' if permanent else 'PENDING', payload)
                if permanent:
                    query('INSERT INTO SC_Data.TDAAlert (ID,AlertType,ProductID,Message,CreatedAt) VALUES (?,?,?,?,CURRENT_TIMESTAMP)',
                          uuid.uuid4().hex, 'SUPPLIER_DISPATCH_FAILED', payload['request']['productId'],
                          'Supplier simulator rejected order ' + payload['orderId'] + '; check the supplier reference and retry policy.')
        iris.sql.exec('COMMIT')
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise


def dispatch(run_id):
    try:
        claimed, response = _claim(run_id)
        if response is not None:
            return response
        event_id, payload = claimed
        token = payload['claimToken']
        request = Request(URL, data=json.dumps(payload['simRequest']).encode('utf-8'),
                          headers={'Content-Type': 'application/json'}, method='POST')
        try:
            with urlopen(request, timeout=10) as result:
                supplier = json.load(result)
            if supplier.get('requestId') != event_id or supplier.get('accepted') is not True:
                raise ValueError('Invalid supplier response')
            arrival = datetime.fromisoformat(supplier['arrivalAt'])
            if arrival.tzinfo is not None or arrival < datetime.fromisoformat(payload['simRequest']['orderedAt']):
                raise ValueError('Invalid supplier arrival')
        except HTTPError as exc:
            permanent = 400 <= exc.code < 500
            _failure(run_id, event_id, token, permanent)
            return {'http_status': 409 if permanent else 503, 'error': 'Supplier simulator rejected or could not process the order'}
        except (URLError, TimeoutError, ValueError, KeyError, TypeError, json.JSONDecodeError):
            _failure(run_id, event_id, token, False)
            return {'http_status': 503, 'error': 'Supplier simulator unavailable or returned an invalid response'}
        iris.sql.exec('START TRANSACTION')
        try:
            _lock(run_id)
            rows = query('SELECT Payload,Status FROM SC_Data.TDASimulationEvent WHERE ID=? AND RunID=?', event_id, run_id)
            current, status = json.loads(str(rows[0][0])), rows[0][1]
            if status != 'DISPATCHING' or current.get('claimToken') != token:
                iris.sql.exec('ROLLBACK')
                return {'http_status': 409, 'error': 'Dispatch claim has changed'}
            current['supplierResult'] = supplier
            order_id = current['orderId']
            query('UPDATE SC_Data.PurchaseOrder SET orderStatus=?,orderPlacedDate=CAST(? AS TIMESTAMP) WHERE uid=?', 'Open', current['simRequest']['orderedAt'], order_id)
            query('UPDATE SC_Data.PurchaseOrderLine SET status=? WHERE purchaseOrderId=?', 'Open', order_id)
            delivery_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-supplier-delivery:' + event_id).hex
            delivery = json.dumps({'orderId': order_id, 'supplierEventId': event_id, 'supplierResult': supplier}, separators=(',', ':'))
            query('INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES (?,?,?,CAST(? AS TIMESTAMP),?,?)',
                  delivery_id, run_id, 'SUPPLIER_DELIVERY', arrival.strftime('%Y-%m-%d %H:%M:%S'), 'PENDING', delivery)
            _save(event_id, 'COMPLETED', current)
            iris.sql.exec('COMMIT')
        except Exception:
            iris.sql.exec('ROLLBACK')
            raise
        return {'http_status': 200, 'processed': 1, 'orderId': order_id, 'deliveryEventId': delivery_id,
                'arrivalAt': arrival.strftime('%Y-%m-%d %H:%M:%S'), 'offsetHours': supplier['offsetHours']}
    except (ValueError, KeyError, TypeError, InvalidOperation, OverflowError, json.JSONDecodeError) as exc:
        return {'http_status': 400, 'error': str(exc)}
