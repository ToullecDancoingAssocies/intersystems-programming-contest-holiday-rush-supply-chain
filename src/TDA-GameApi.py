"""REST persistence for game orders and actual pickup confirmations."""
import json
import importlib.util
import math
import time
import uuid
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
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
            if any(Decimal(str(value)).quantize(Decimal('.001')) != Decimal(str(value)) for value in (duration, speed)):
                raise ValueError('Game duration and simulated hour must use at most three decimal places')
            run_id = uuid.uuid4().hex
            now = round(time.time(), 3)
            try:
                datetime.fromtimestamp(now) + timedelta(hours=duration / speed)
            except OverflowError as exc:
                raise ValueError('Simulated game end exceeds the supported calendar') from exc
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
                # Snapshot initial physical storage under the shared stock lock.
                if not query("SELECT ID FROM SC_Data.TDAReservationControl WHERE ID='GLOBAL'"):
                    query("INSERT INTO SC_Data.TDAReservationControl (ID,Revision) VALUES ('GLOBAL',0)")
                query("UPDATE SC_Data.TDAReservationControl SET Revision=Revision+1 WHERE ID='GLOBAL'")
                storage_spec = importlib.util.spec_from_file_location('tda_storage', '/opt/tda-python/TDA-StorageCosts.py')
                storage = importlib.util.module_from_spec(storage_spec)
                storage_spec.loader.exec_module(storage)
                storage.initialize(run_id, snapshot, datetime.fromtimestamp(now).strftime('%Y-%m-%d %H:%M:%S.%f'))
                storage_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-storage-policy:' + run_id).hex
                query('INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES (?,?,?,CAST(? AS TIMESTAMP),?,?)', storage_id, run_id, 'STORAGE_POLICY', datetime.fromtimestamp(now).strftime('%Y-%m-%d %H:%M:%S.%f'), 'ACTIVE', '{}')
                # Freeze each supplier association once for the life of this game.
                references = query('SELECT ps.uid,ps.productId,ps.supplierId,ps.leadTime,ps.leadTimeUnit,ps.unitPrice,ps.currency,ps.unitOfMeasure,w.UnitWeightKg FROM SC_Data.ProductSupplier ps LEFT JOIN SC_Data.TDAProductSupplierWeight w ON w.ProductSupplierID=ps.uid ORDER BY ps.uid')
                for assoc, product, supplier, lead, lead_unit, price, currency, unit, weight in references:
                    reference_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-run-supplier-reference:' + run_id + ':' + str(assoc)).hex
                    reference = {'associationId': str(assoc), 'productId': str(product), 'supplierId': str(supplier),
                                 'leadTime': None if lead in (None, '') else str(lead), 'leadTimeUnit': lead_unit or None,
                                 'unitPrice': None if price in (None, '') else str(price), 'currency': currency or None,
                                 'unit': unit or None, 'unitWeightKg': None if weight in (None, '') else str(weight)}
                    body = json.dumps(reference, ensure_ascii=False, separators=(',', ':'))
                    if len(body) > 4000:
                        raise ValueError('Supplier reference is too large to snapshot')
                    query('INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES (?,?,?,CAST(? AS TIMESTAMP),?,?)', reference_id, run_id, 'SUPPLIER_REFERENCE', datetime.fromtimestamp(now).strftime('%Y-%m-%d %H:%M:%S'), 'SNAPSHOT', body)
                prices = query('SELECT ProductID,UnitPrice,Currency FROM SC_Data.TDAProductSalePrice ORDER BY ProductID')
                for product, price, currency in prices:
                    price_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-run-sale-price:' + run_id + ':' + str(product)).hex
                    price_body = json.dumps({'productId': str(product), 'unitPrice': str(price), 'currency': str(currency)}, separators=(',', ':'))
                    query('INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES (?,?,?,CAST(? AS TIMESTAMP),?,?)', price_id, run_id, 'SALE_PRICE_REFERENCE', datetime.fromtimestamp(now).strftime('%Y-%m-%d %H:%M:%S'), 'SNAPSHOT', price_body)
                for position, team, slot in ((1, 1, 1), (2, 1, 2), (3, 2, 1)):
                    query('INSERT INTO SC_Data.TDAEmployee (ID,RunID,Name,TeamCode,TeamPosition) VALUES (?,?,?,?,?)', run_id + '-E' + str(position), run_id, 'Employee ' + str(position), team, slot)
                for team in (1, 2):
                    query('INSERT INTO SC_Data.TDATeamPriority (ID,RunID,TeamCode,Priority,EffectiveAt,UpdatedBy) VALUES (?,?,?,?,CAST(? AS TIMESTAMP),?)',
                          run_id + '-T' + str(team), run_id, team, 'RECEPTION', datetime.fromtimestamp(now).strftime('%Y-%m-%d %H:%M:%S'), 'DEFAULT')
                policy_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-order-component-policy:' + run_id).hex
                query('INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES (?,?,?,CAST(? AS TIMESTAMP),?,?)', policy_id, run_id, 'ORDER_COMPONENT_POLICY', datetime.fromtimestamp(now).strftime('%Y-%m-%d %H:%M:%S'), 'ACTIVE', '{}')
                clock_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-work-clock:' + run_id).hex
                query('INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES (?,?,?,CAST(? AS TIMESTAMP),?,?)',
                      clock_id, run_id, 'WORK_CLOCK', datetime.fromtimestamp(now).strftime('%Y-%m-%d %H:%M:%S.%f'), 'ACTIVE', '{}')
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
            # Preserve the physical requirement per sold unit and sales line.
            line_components = [components.required_items([{'productId': line['productId'], 'quantity': 1}], bom_for_product) for line in event['lines']]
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
                    price_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-run-sale-price:' + run_id + ':' + str(line['productId'])).hex
                    frozen_price = query("SELECT Payload FROM SC_Data.TDASimulationEvent WHERE ID=? AND RunID=? AND EventType='SALE_PRICE_REFERENCE' AND Status='SNAPSHOT'", price_id, run_id)
                    sale_price, sale_currency = None, None
                    if frozen_price:
                        reference = json.loads(str(frozen_price[0][0]))
                        if reference.get('productId') != line['productId']:
                            raise ValueError('Frozen selling price has an invalid product')
                        sale_price = Decimal(str(reference['unitPrice']))
                        sale_currency = reference['currency']
                        if not sale_price.is_finite() or sale_price < 0 or sale_currency != 'USD':
                            raise ValueError('Invalid selling price or unsupported currency')
                        line_value = (sale_price * Decimal(str(line['quantity']))).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
                        if line_value >= Decimal('10000000000000'):
                            raise ValueError('Order line value is out of SCO range')
                        query('INSERT INTO SC_Data.SalesOrderLine (uid, salesOrderId, lineNumber, productId, quantity, unitOfMeasure, status, value, valueCurrency) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)', line_id, order_id, str(index), line['productId'], line['quantity'], 'Each', 'Active', str(line_value), sale_currency)
                    else:
                        query('INSERT INTO SC_Data.SalesOrderLine (uid, salesOrderId, lineNumber, productId, quantity, unitOfMeasure, status) VALUES (?, ?, ?, ?, ?, ?, ?)', line_id, order_id, str(index), line['productId'], line['quantity'], 'Each', 'Active')
                    component_payload = json.dumps({'orderId': order_id, 'lineId': line_id, 'componentsPerUnit': line_components[index-1], 'unitSalePrice': None if sale_price is None else str(sale_price), 'currency': sale_currency}, ensure_ascii=False, separators=(',', ':'))
                    if len(component_payload) > 4000:
                        raise ValueError('Order component snapshot is too large')
                    component_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-order-components:' + line_id).hex
                    query('INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES (?,?,?,CAST(? AS TIMESTAMP),?,?)', component_id, run_id, 'ORDER_COMPONENTS', placed, 'SNAPSHOT', component_payload)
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
