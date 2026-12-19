"""REST persistence for game orders and actual pickup confirmations."""
import json
import importlib.util
import math
import time
import uuid
from datetime import datetime, timedelta
import iris


def response(status, **fields):
    return json.dumps(dict(http_status=status, **fields))


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


def handle(action, run_id, order_id, payload, user):
    try:
        data = json.loads(payload) if payload else {}
        if not isinstance(data, dict):
            raise ValueError('JSON object required')
        if action == 'start':
            game = data['gameId']
            duration, speed = float(data['durationSeconds']), float(data['hourSeconds'])
            if not isinstance(game, str) or not game or len(game) > 128 or not (math.isfinite(duration) and math.isfinite(speed) and 0 < duration <= 604800 and 0 < speed <= 604800):
                raise ValueError('Invalid game settings')
            run_id = uuid.uuid4().hex
            now = round(time.time(), 3)
            spec = importlib.util.spec_from_file_location('tda_settings', '/opt/tda-python/TDA-WarehouseSettings.py')
            settings = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(settings)
            iris.sql.exec('START TRANSACTION')
            try:
                settings.lock_configuration()
                snapshot = json.dumps(settings.snapshot(), ensure_ascii=False, separators=(',', ':'))
                if len(snapshot) > 16000:
                    raise ValueError('Settings snapshot exceeds 16000 characters')
                query('INSERT INTO SC_Data.TDAGameRun (ID, GameID, StartedEpoch, DurationSeconds, HourSeconds, SettingsSnapshot) VALUES (?, ?, ?, ?, ?, ?)', run_id, game, now, duration, speed, snapshot)
                for position, team, slot in ((1, 1, 1), (2, 1, 2), (3, 2, 1)):
                    query('INSERT INTO SC_Data.TDAEmployee (ID,RunID,Name,TeamCode,TeamPosition) VALUES (?,?,?,?,?)', run_id + '-E' + str(position), run_id, 'Employee ' + str(position), team, slot)
                iris.sql.exec('COMMIT')
            except Exception:
                iris.sql.exec('ROLLBACK')
                raise
            return response(201, runId=run_id, startedEpoch=now,
                            simulatedStart=datetime.fromtimestamp(now).strftime('%Y-%m-%d %H:%M:%S'))
        if action == 'settings':
            rows = query('SELECT SettingsSnapshot FROM SC_Data.TDAGameRun WHERE ID=?', run_id)
            if not rows:
                return response(404, error='Game run not found')
            if rows[0][0] in (None, ''):
                return response(409, error='Legacy game has no settings snapshot')
            return response(200, runId=run_id, configuration=json.loads(str(rows[0][0])))
        if action == 'employees':
            if not query('SELECT ID FROM SC_Data.TDAGameRun WHERE ID=?', run_id):
                return response(404, error='Game run not found')
            rows = query('SELECT ID,Name,TeamCode,TeamPosition FROM SC_Data.TDAEmployee WHERE RunID=? ORDER BY TeamCode,TeamPosition', run_id)
            if not rows:
                return response(409, error='Legacy game has no employee roster')
            return response(200, runId=run_id, employees=[{'id': str(uid), 'name': str(name), 'team': int(team), 'position': int(position),
                            'normalStart': '06:00' if int(team) == 1 else '14:00',
                            'normalEnd': '14:00' if int(team) == 1 else '22:00'}
                           for uid, name, team, position in rows])
        run = query('SELECT StartedEpoch, DurationSeconds, HourSeconds FROM SC_Data.TDAGameRun WHERE ID=?', run_id)
        if not run:
            return response(404, error='Game run not found')
        start, duration, speed = map(float, run[0])
        if action == 'details':
            elapsed = max(0, min(time.time() - start, duration))
            simulated_start = datetime.fromtimestamp(start)
            return response(200, runId=run_id, startedEpoch=start, durationSeconds=duration,
                            hourSeconds=speed, simulatedStart=simulated_start.strftime('%Y-%m-%d %H:%M:%S'),
                            simulatedNow=(simulated_start + timedelta(hours=elapsed / speed)).strftime('%Y-%m-%d %H:%M:%S'),
                            active=start <= time.time() <= start + duration)
        if action == 'order':
            event = data['event']
            if not isinstance(event, dict) or event.get('type') != 'customer_order':
                raise ValueError('customer order required')
            spec = importlib.util.spec_from_file_location('tda_game_rules', '/opt/tda-python/TDA-GameRules.py')
            rules = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(rules)
            rules.validate_game({'game': {'id': 'validation', 'simulatedStart': 'current-date-time', 'realDurationSeconds': duration, 'simulatedHourDurationSeconds': speed}, 'events': [event]})
            event_id = event['id']
            if not isinstance(event_id, str) or not event_id or len(event_id) > 128:
                raise ValueError('Invalid event ID')
            if time.time() > start + duration:
                return response(409, error='Game has ended')
            if query('SELECT ID FROM SC_Data.TDAGameOrder WHERE RunID=? AND EventID=?', run_id, event_id):
                return response(409, error='Event already recorded')
            customer = query('SELECT primaryLocationId, shipToLocationId FROM SC_Data.Customer WHERE uid=?', event['customerId'])
            if not customer:
                return response(400, error='Unknown customer: ' + event['customerId'])
            location = customer[0][1] or customer[0][0]
            if not location:
                return response(400, error='Customer has no delivery location')
            for line in event['lines']:
                if not query('SELECT uid FROM SC_Data.Product WHERE uid=?', line['productId']):
                    return response(400, error='Unknown product: ' + line['productId'])
            spec = importlib.util.spec_from_file_location('tda_order_components', '/opt/tda-python/TDA-OrderComponents.py')
            components = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(components)
            def bom_for_product(product_id):
                return query('SELECT itemId, quantity, unitOfMeasure, isAlternate FROM SC_Data.BOM WHERE productId=?', product_id)
            required_items = components.required_items(event['lines'], bom_for_product)
            body = json.dumps(event, ensure_ascii=False, separators=(',', ':'))
            if len(body) > 16000:
                raise ValueError('Order too large')
            order_id = uuid.uuid5(uuid.NAMESPACE_URL, run_id + ':' + event_id).hex
            simulated_start = datetime.fromtimestamp(start)
            placed = (simulated_start + timedelta(hours=event['sendStep'])).strftime('%Y-%m-%d %H:%M:%S')
            requested = (simulated_start + timedelta(hours=event['requestedDeliveryStep'])).strftime('%Y-%m-%d %H:%M:%S')
            iris.sql.exec('START TRANSACTION')
            try:
                query('INSERT INTO SC_Data.SalesOrder (uid, customerId, orderStatus, orderPlacedDate, requestedDeliveryDate, shipToLocationId) VALUES (?, ?, ?, CAST(? AS TIMESTAMP), CAST(? AS TIMESTAMP), ?)', order_id, event['customerId'], 'Open', placed, requested, location)
                for index, line in enumerate(event['lines'], 1):
                    line_id = order_id + '-' + str(index)
                    query('INSERT INTO SC_Data.SalesOrderLine (uid, salesOrderId, lineNumber, productId, quantity, unitOfMeasure, status) VALUES (?, ?, ?, ?, ?, ?, ?)', line_id, order_id, str(index), line['productId'], line['quantity'], 'Each', 'Active')
                query('INSERT INTO SC_Data.TDAGameOrder (ID, RunID, EventID, Payload) VALUES (?, ?, ?, ?)', order_id, run_id, event_id, body)
                spec = importlib.util.spec_from_file_location('tda_reservations', '/opt/tda-python/TDA-Reservations.py')
                reservations = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(reservations)
                reservations.reconcile()
                iris.sql.exec('COMMIT')
            except Exception:
                iris.sql.exec('ROLLBACK')
                raise
            return response(201, orderId=order_id, eventId=event_id, requiredItems=required_items)
        if action == 'list':
            rows = query('SELECT ID, EventID, Payload, PickupEpoch, PickupBy FROM SC_Data.TDAGameOrder WHERE RunID=? ORDER BY EventID', run_id)
            orders = []
            for oid, eid, body, pickup, pickup_by in rows:
                orders.append({'orderId': oid, 'eventId': eid, 'event': json.loads(body), 'pickupStep': None if pickup in (None, '') else max(0, (float(pickup) - start) / speed), 'pickupBy': pickup_by})
            return response(200, runId=run_id, orders=orders)
        if action == 'pickup':
            rows = query('SELECT PickupEpoch FROM SC_Data.TDAGameOrder WHERE ID=? AND RunID=?', order_id, run_id)
            if not rows:
                return response(404, error='Order not found')
            now = round(time.time(), 3)
            if rows[0][0] not in (None, ''):
                return response(409, error='Pickup already confirmed')
            if now > start + duration:
                return response(409, error='Game has ended')
            query('UPDATE SC_Data.TDAGameOrder SET PickupEpoch=?, PickupBy=? WHERE ID=? AND RunID=? AND PickupEpoch IS NULL', now, user, order_id, run_id)
            return response(200, orderId=order_id, pickupStep=max(0, (now-start)/speed), pickupBy=user)
        return response(400, error='Unknown operation')
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        return response(400, error=str(exc))
