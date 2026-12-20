"""Indoor readings and independent inventory blocks, using simulated dates."""
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_UP
import importlib.util
import json
import time
import uuid
import iris


def query(sql, *args):
    try:
        return list(iris.sql.prepare(sql).execute(*args))
    except Exception as exc:
        if getattr(exc, 'sqlcode', None) == 100:
            return []
        raise


def module(filename, name):
    spec = importlib.util.spec_from_file_location(name, '/opt/tda-python/' + filename)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


def simulated_date(value):
    if not isinstance(value, str) or len(value) != 10:
        raise ValueError('A simulated ISO date is required')
    return date.fromisoformat(value)


def simulated_timestamp(value):
    if not isinstance(value, str) or len(value) != 19:
        raise ValueError('A simulated timestamp is required')
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is not None or parsed.microsecond:
        raise ValueError('Use a simulated local timestamp without timezone or fractions')
    return parsed.strftime('%Y-%m-%d %H:%M:%S')


def game_date_error(run_id, as_of):
    runs = query('SELECT StartedEpoch,DurationSeconds,HourSeconds FROM SC_Data.TDAGameRun WHERE ID=?', run_id)
    if not runs:
        return 'Unknown game run'
    start, duration, speed = map(float, runs[0])
    now = time.time()
    if not start <= now <= start + duration:
        return 'Game is not active'
    first = datetime.fromtimestamp(start)
    current = first + timedelta(hours=(now-start)/speed)
    if not first.date() <= as_of <= current.date():
        return 'Date is outside the elapsed game period'
    return None


def number(value, name, minimum, maximum):
    if isinstance(value, bool):
        raise ValueError('Invalid ' + name)
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError('Invalid ' + name)
    if not result.is_finite() or result < minimum or result > maximum or result.as_tuple().exponent < -2:
        raise ValueError('Invalid ' + name)
    return result


def required_text(value, name, length):
    if not isinstance(value, str) or not value.strip() or len(value) > length:
        raise ValueError('Invalid ' + name)
    return value


def lock():
    if not query('SELECT ID FROM SC_Data.TDAReservationControl WHERE ID=?', 'GLOBAL'):
        query('INSERT INTO SC_Data.TDAReservationControl (ID,Revision) VALUES (?,0)', 'GLOBAL')
    query('UPDATE SC_Data.TDAReservationControl SET Revision=Revision+1 WHERE ID=?', 'GLOBAL')


def alert(kind, product_id, message):
    query('INSERT INTO SC_Data.TDAAlert (ID,AlertType,ProductID,Message,CreatedAt) VALUES (?,?,?,?,CURRENT_TIMESTAMP)',
          uuid.uuid4().hex, kind, product_id, message)


def block_id(inventory_id, block_type):
    return uuid.uuid5(uuid.NAMESPACE_URL, 'tda-inventory-block:' + block_type + ':' + inventory_id).hex


def set_block(inventory_id, product_id, block_type, active, reason, changed_at, reading_id=None):
    key = block_id(inventory_id, block_type)
    rows = query('SELECT ID,Active,Reason,CAST(ChangedAt AS VARCHAR(40)) FROM SC_Data.TDAInventoryBlock WHERE InventoryID=? AND BlockType=?', inventory_id, block_type)
    if len(rows) > 1:
        raise ValueError('Multiple blocks exist for the same inventory and type')
    if rows:
        key = rows[0][0]
    was_active = bool(rows and int(rows[0][1]))
    if was_active and active and block_type in ('ENVIRONMENT', 'ENV_POLICY'):
        return False
    if rows:
        previous = datetime.fromisoformat(str(rows[0][3]))
        proposed = datetime.fromisoformat(changed_at)
        # Expiration APIs accept a date, so changes on the same day are ordered
        # by transaction rather than by their artificial midnight timestamp.
        older = proposed.date() < previous.date() if block_type == 'EXPIRATION' else proposed < previous
        if older:
            raise ValueError('Block change precedes the latest recorded change')
        if was_active == active and str(rows[0][2]) == reason:
            return False
    if not rows:
        if not active:
            return False
        if reading_id is None:
            query('INSERT INTO SC_Data.TDAInventoryBlock (ID,InventoryID,BlockType,Active,Reason,ReadingID,ChangedAt) VALUES (?,?,?,?,?,NULL,CAST(? AS TIMESTAMP))',
                  key, inventory_id, block_type, 1, reason, changed_at)
        else:
            query('INSERT INTO SC_Data.TDAInventoryBlock (ID,InventoryID,BlockType,Active,Reason,ReadingID,ChangedAt) VALUES (?,?,?,?,?,?,CAST(? AS TIMESTAMP))',
                  key, inventory_id, block_type, 1, reason, reading_id, changed_at)
    else:
        if reading_id is None:
            query('UPDATE SC_Data.TDAInventoryBlock SET Active=?,Reason=?,ReadingID=NULL,ChangedAt=CAST(? AS TIMESTAMP) WHERE ID=?',
                  int(active), reason, changed_at, key)
        else:
            query('UPDATE SC_Data.TDAInventoryBlock SET Active=?,Reason=?,ReadingID=?,ChangedAt=CAST(? AS TIMESTAMP) WHERE ID=?',
                  int(active), reason, reading_id, changed_at, key)
    if active and not was_active:
        alert('EXPIRATION' if block_type == 'EXPIRATION' else 'ENVIRONMENT_POLICY_MISSING' if block_type == 'ENV_POLICY' else 'ENVIRONMENT', product_id,
              block_type + ' block for inventory ' + inventory_id + ': ' + reason)
    return active and not was_active


def save_policy(product_id, data, username):
    required_text(product_id, 'productId', 256)
    if not query('SELECT uid FROM SC_Data.Product WHERE uid=?', product_id):
        raise ValueError('Unknown product')
    tmin = number(data.get('temperatureMin'), 'temperatureMin', Decimal('-273.15'), Decimal('9999.99'))
    tmax = number(data.get('temperatureMax'), 'temperatureMax', Decimal('-273.15'), Decimal('9999.99'))
    hmin = number(data.get('humidityMin'), 'humidityMin', Decimal('0'), Decimal('100'))
    hmax = number(data.get('humidityMax'), 'humidityMax', Decimal('0'), Decimal('100'))
    if tmin > tmax or hmin > hmax:
        raise ValueError('Minimum must not exceed maximum')
    rows = query('SELECT ID FROM SC_Data.TDAItemEnvironmentPolicy WHERE ProductID=?', product_id)
    if len(rows) > 1:
        raise ValueError('Multiple product policies require manual reconciliation')
    values = (str(tmin), str(tmax), str(hmin), str(hmax))
    if rows:
        query('UPDATE SC_Data.TDAItemEnvironmentPolicy SET TemperatureMin=?,TemperatureMax=?,HumidityMin=?,HumidityMax=?,Severity=?,ExposureMinutes=?,DefinedBy=? WHERE ID=?',
              *values, 'CRITICAL', 0, username, rows[0][0])
    else:
        key = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-environment-policy:' + product_id).hex
        query('INSERT INTO SC_Data.TDAItemEnvironmentPolicy (ID,ProductID,TemperatureMin,TemperatureMax,HumidityMin,HumidityMax,Severity,ExposureMinutes,DefinedBy) VALUES (?,?,?,?,?,?,?,?,?)',
              key, product_id, *values, 'CRITICAL', 0, username)
    return {'http_status': 200, 'productId': product_id, 'policy': {'temperatureMin': str(tmin), 'temperatureMax': str(tmax), 'humidityMin': str(hmin), 'humidityMax': str(hmax)}}


def get_policy(product_id):
    required_text(product_id, 'productId', 256)
    rows = query('SELECT TemperatureMin,TemperatureMax,HumidityMin,HumidityMax,DefinedBy FROM SC_Data.TDAItemEnvironmentPolicy WHERE ProductID=?', product_id)
    if not rows:
        return {'http_status': 404, 'error': 'No policy for product'}
    if len(rows) != 1:
        raise ValueError('Multiple product policies require manual reconciliation')
    row = rows[0]
    return {'http_status': 200, 'productId': product_id, 'policy': {'temperatureMin': str(row[0]), 'temperatureMax': str(row[1]), 'humidityMin': str(row[2]), 'humidityMax': str(row[3]), 'definedBy': row[4]}}


def list_readings(area):
    if area and area not in ('A', 'B'):
        raise ValueError('Only storage areas A and B are monitored')
    sql = 'SELECT TOP 100 ID,AreaID,CAST(ObservedAt AS VARCHAR(32)),Temperature,Humidity,Source FROM SC_Data.TDAEnvironmentReading'
    args = []
    if area:
        sql += ' WHERE AreaID=?'
        args.append(area)
    else:
        sql += " WHERE AreaID IN ('A','B')"
    sql += ' ORDER BY ObservedAt DESC, ID DESC'
    rows = query(sql, *args)
    return {'http_status': 200, 'limit': 100, 'readings': [{'id': row[0], 'areaId': row[1], 'observedAt': str(row[2]), 'temperature': str(row[3]), 'humidity': str(row[4]), 'source': row[5]} for row in rows]}


def inspect_inventory(inventory, run_id, reading_id, observed, temperature, humidity, clock, task_time, on_change=None):
    missing, blocked = set(), 0
    policies = {}
    for product, tmin, tmax, hmin, hmax in query('SELECT ProductID,TemperatureMin,TemperatureMax,HumidityMin,HumidityMax FROM SC_Data.TDAItemEnvironmentPolicy'):
        policies.setdefault(product, []).append((tmin, tmax, hmin, hmax))
    existing = {}
    for stock, kind, active, reason in query("SELECT InventoryID,BlockType,Active,Reason FROM SC_Data.TDAInventoryBlock WHERE BlockType IN ('ENV_POLICY','ENVIRONMENT')"):
        key = (str(stock), str(kind))
        if key in existing:
            raise ValueError('Multiple blocks exist for the same inventory and type')
        existing[key] = (bool(active), str(reason))
    for inventory_id, product_id, quantity in inventory:
        rows = policies.get(product_id, [])
        policy_block = existing.get((str(inventory_id), 'ENV_POLICY'))
        if not rows:
            missing.add(product_id)
            if not policy_block or not policy_block[0]:
                if on_change:
                    on_change()
                set_block(inventory_id, product_id, 'ENV_POLICY', True, 'MISSING_POLICY', observed, reading_id)
            continue
        if len(rows) != 1:
            raise ValueError('Multiple product policies require manual reconciliation')
        if policy_block and (policy_block[0] or policy_block[1] != 'POLICY_AVAILABLE'):
            if on_change:
                on_change()
            set_block(inventory_id, product_id, 'ENV_POLICY', False, 'POLICY_AVAILABLE', observed, reading_id)
        tmin, tmax, hmin, hmax = (Decimal(str(v)) for v in rows[0])
        if temperature < tmin or temperature > tmax or humidity < hmin or humidity > hmax:
            current_block = existing.get((str(inventory_id), 'ENVIRONMENT'))
            new_block = not current_block or not current_block[0]
            if new_block and on_change:
                on_change()
            if new_block and set_block(inventory_id, product_id, 'ENVIRONMENT', True, 'OUT_OF_RANGE', observed, reading_id):
                event_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-inspection:' + inventory_id + ':' + reading_id).hex
                provenance = query('SELECT UnitWeightKg FROM SC_Data.TDAInventoryProvenance WHERE InventoryID=?', inventory_id)
                weight = Decimal(str(provenance[0][0])) if provenance else None
                payload = json.dumps({'inventoryId': inventory_id, 'productId': product_id, 'readingId': reading_id,
                                      'quantity': str(quantity), 'unitWeightKg': str(weight) if weight is not None else None}, separators=(',', ':'))
                query('INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES (?,?,?,CAST(? AS TIMESTAMP),?,?)',
                      event_id, run_id, 'ENVIRONMENT_INSPECTION', observed, 'PENDING', payload)
                total_weight = (Decimal(str(quantity)) * weight).quantize(Decimal('.001'), rounding=ROUND_UP) if weight is not None and weight.is_finite() and weight > 0 else None
                if clock and total_weight is not None and 0 < total_weight < Decimal('1000000000000000'):
                    task_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-auto-environment-inspection:' + event_id).hex
                    query('INSERT INTO SC_Data.TDAWarehouseTask (ID,RunID,RequestID,TaskType,SourceID,WeightKg,CompletedKg,ProgressFine,Status,CreatedAt) VALUES (?,?,?,?,?,?,0,0,?,CAST(? AS TIMESTAMP))', task_id, run_id, 'auto-' + task_id, 'ENV_INSPECTION', event_id, str(total_weight), 'WAITING', task_time.strftime('%Y-%m-%d %H:%M:%S.%f'))
                else:
                    alert('ENV_INSPECTION_WEIGHT_MISSING', product_id, 'Environmental inspection ' + event_id + ' requires a valid unit weight and game work clock.')
                blocked += 1
    return blocked, sorted(missing)


def reading(data, reservations=None):
    reading_id = required_text(data.get('readingId'), 'readingId', 64)
    area = required_text(data.get('areaId'), 'areaId', 32)
    run_id = required_text(data.get('runId'), 'runId', 64)
    source = required_text(data.get('source'), 'source', 64)
    observed = simulated_timestamp(data.get('observedAt'))
    temperature = number(data.get('temperature'), 'temperature', Decimal('-273.15'), Decimal('9999.99'))
    humidity = number(data.get('humidity'), 'humidity', Decimal('0'), Decimal('100'))
    if area not in ('A', 'B'):
        raise ValueError('Only storage areas A and B are monitored')
    runs = query('SELECT StartedEpoch,DurationSeconds,HourSeconds FROM SC_Data.TDAGameRun WHERE ID=?', run_id)
    if not runs:
        raise ValueError('Unknown game run')
    start, duration, speed = map(float, runs[0])
    now = time.time()
    game_start = datetime.fromtimestamp(start)
    game_now = game_start + timedelta(hours=min(max(0, now-start), duration)/speed)
    measured = datetime.fromisoformat(observed)
    if now < start or measured < game_start.replace(microsecond=0) or measured > game_now:
        return {'http_status': 409, 'error': 'Reading time is outside the elapsed game period'}
    clock_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-work-clock:' + run_id).hex
    clock = query("SELECT CAST(ScheduledAt AS VARCHAR(40)) FROM SC_Data.TDASimulationEvent WHERE ID=? AND EventType='WORK_CLOCK'", clock_id)
    task_time = max(measured, datetime.fromisoformat(str(clock[0][0]))) if clock else measured
    reading_event_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-reading:' + reading_id).hex
    existing = query('SELECT AreaID,CAST(ObservedAt AS VARCHAR(32)),Temperature,Humidity,Source FROM SC_Data.TDAEnvironmentReading WHERE ID=?', reading_id)
    if existing:
        old = existing[0]
        event = query('SELECT RunID FROM SC_Data.TDASimulationEvent WHERE ID=? AND EventType=?', reading_event_id, 'ENVIRONMENT_READING')
        if not event or event[0][0] != run_id or (str(old[0]), str(old[1]), Decimal(str(old[2])), Decimal(str(old[3])), str(old[4])) != (area, observed, temperature, humidity, source):
            return {'http_status': 409, 'error': 'readingId was already used with different data'}
        return {'http_status': 200, 'readingId': reading_id, 'duplicate': True, 'newBlocks': 0, 'missingPolicies': []}
    prior = query('SELECT CAST(ScheduledAt AS VARCHAR(32)),Payload FROM SC_Data.TDASimulationEvent WHERE RunID=? AND EventType=?', run_id, 'ENVIRONMENT_READING')
    for previous_time, payload in prior:
        event_data = json.loads(payload)
        previous_area = event_data.get('areaId')
        if previous_area is None and event_data.get('readingId'):
            previous = query('SELECT AreaID FROM SC_Data.TDAEnvironmentReading WHERE ID=?', event_data['readingId'])
            previous_area = previous[0][0] if previous else None
        if previous_area == area and observed < str(previous_time):
            return {'http_status': 409, 'error': 'Out-of-order reading for this area and game'}
    query('INSERT INTO SC_Data.TDAEnvironmentReading (ID,AreaID,ObservedAt,Temperature,Humidity,Source) VALUES (?,?,CAST(? AS TIMESTAMP),?,?,?)',
          reading_id, area, observed, str(temperature), str(humidity), source)
    query('INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES (?,?,?,CAST(? AS TIMESTAMP),?,?)',
          reading_event_id, run_id, 'ENVIRONMENT_READING', observed, 'COMPLETED', json.dumps({'readingId': reading_id, 'areaId': area}, separators=(',', ':')))
    inventory = query('SELECT i.uid,i.productId,i.quantity FROM SC_Data.ProductInventory i JOIN SC_Data.TDAStorageCell c ON c.ID=i.locationNumber WHERE c.AreaID=? AND i.quantity>0 ORDER BY i.uid', area)
    before = [None]
    def capture_before():
        if reservations is not None and before[0] is None:
            before[0] = reservations.physical_snapshot()
    blocked, missing = inspect_inventory(inventory, run_id, reading_id, observed, temperature, humidity, clock, task_time, capture_before)
    if reservations is not None and before[0] is not None and reservations.physical_snapshot() != before[0]:
        reservations.reconcile(previous_physical=before[0])
    return {'http_status': 201, 'readingId': reading_id, 'duplicate': False, 'newBlocks': blocked, 'missingPolicies': missing}


def scan_expiration(data):
    as_of = simulated_date(data.get('asOf'))
    inventory_id = data.get('inventoryId')
    args = []
    sql = 'SELECT uid,productId,CAST(expirationDate AS VARCHAR(32)) FROM SC_Data.ProductInventory WHERE quantity>0'
    if inventory_id is not None:
        required_text(inventory_id, 'inventoryId', 256)
        sql += ' AND uid=?'
        args.append(inventory_id)
    rows = query(sql, *args)
    if inventory_id is not None and not rows:
        raise ValueError('No positive physical inventory found')
    existing = {}
    for stock, active, reason in query("SELECT InventoryID,Active,Reason FROM SC_Data.TDAInventoryBlock WHERE BlockType='EXPIRATION'"):
        key = str(stock)
        if key in existing:
            raise ValueError('Multiple blocks exist for the same inventory and type')
        existing[key] = (bool(active), str(reason))
    count = 0
    for uid, product, expiry in rows:
        expiry_date = date.fromisoformat(str(expiry)[:10]) if expiry else None
        reason = 'MISSING_EXPIRATION' if expiry_date is None else 'EXPIRED' if expiry_date < as_of else 'VALID'
        current = existing.get(str(uid))
        if (not current and reason == 'VALID') or (current and current == (reason != 'VALID', reason)):
            continue
        if set_block(uid, product, 'EXPIRATION', reason != 'VALID', reason, as_of.isoformat() + ' 00:00:00'):
            count += 1
    return {'http_status': 200, 'asOf': as_of.isoformat(), 'examined': len(rows), 'newBlocks': count}


def update_expiration(inventory_id, data):
    required_text(inventory_id, 'inventoryId', 256)
    expiry = simulated_date(data.get('expirationDate'))
    as_of = simulated_date(data.get('asOf'))
    rows = query('SELECT productId FROM SC_Data.ProductInventory WHERE uid=? AND quantity>0', inventory_id)
    if not rows:
        raise ValueError('No positive physical inventory found')
    query('UPDATE SC_Data.ProductInventory SET expirationDate=CAST(? AS TIMESTAMP) WHERE uid=?', expiry.isoformat() + ' 00:00:00', inventory_id)
    reason = 'EXPIRED' if expiry < as_of else 'VALID'
    set_block(inventory_id, rows[0][0], 'EXPIRATION', reason == 'EXPIRED', reason, as_of.isoformat() + ' 00:00:00')
    return {'http_status': 200, 'inventoryId': inventory_id, 'expirationDate': expiry.isoformat(), 'expirationBlocked': reason == 'EXPIRED'}


def get_blocks(inventory_id):
    required_text(inventory_id, 'inventoryId', 256)
    if not query('SELECT uid FROM SC_Data.ProductInventory WHERE uid=?', inventory_id):
        return {'http_status': 404, 'error': 'Unknown inventory'}
    rows = query('SELECT BlockType,Active,Reason,ReadingID,CAST(ChangedAt AS VARCHAR(32)) FROM SC_Data.TDAInventoryBlock WHERE InventoryID=? ORDER BY BlockType', inventory_id)
    return {'http_status': 200, 'inventoryId': inventory_id, 'blocks': [{'type': row[0], 'active': bool(row[1]), 'reason': row[2], 'readingId': row[3], 'changedAt': str(row[4])} for row in rows]}


def handle(action, identifier, payload, username):
    try:
        data = json.loads(payload) if payload else {}
        if not isinstance(data, dict):
            raise ValueError('JSON object required')
        if action == 'blocks':
            return json.dumps(get_blocks(identifier))
        if action == 'policy-get':
            return json.dumps(get_policy(identifier))
        if action == 'readings':
            return json.dumps(list_readings(identifier))
        iris.sql.exec('START TRANSACTION')
        try:
            if action in ('reading', 'reading-batch') or (action in ('expiration-check', 'expiration-update') and data.get('runId') is not None):
                run_id = required_text(data.get('runId'), 'runId', 64)
                query('UPDATE SC_Data.TDAGameRun SET GameID=GameID WHERE ID=?', run_id)
                if action not in ('reading', 'reading-batch'):
                    error = game_date_error(run_id, simulated_date(data.get('asOf')))
                    if error:
                        iris.sql.exec('ROLLBACK')
                        return json.dumps({'http_status': 409, 'error': error})
            lock()
            reservations = None
            previous_physical = None
            if action in ('reading', 'reading-batch', 'expiration-check', 'expiration-update'):
                reservations = module('TDA-Reservations.py', 'tda_reservations')
                if action not in ('reading', 'reading-batch'):
                    previous_physical = reservations.physical_snapshot()
            if action == 'policy':
                result = save_policy(identifier, data, username)
            elif action == 'reading':
                result = reading(data, reservations)
            elif action == 'reading-batch':
                entries = data.get('readings')
                if not isinstance(entries, list) or not 1 <= len(entries) <= 20 or any(not isinstance(item, dict) for item in entries):
                    raise ValueError('One to twenty readings are required')
                results = []
                for item in entries:
                    if item.get('runId') not in (None, run_id):
                        raise ValueError('All readings must belong to the same game')
                    outcome = reading(dict(item, runId=run_id), reservations)
                    if outcome['http_status'] >= 300:
                        iris.sql.exec('ROLLBACK')
                        return json.dumps(outcome)
                    results.append(outcome)
                result = {'http_status': 200, 'runId': run_id, 'readings': results}
            elif action == 'expiration-check':
                result = scan_expiration(data)
            elif action == 'expiration-update':
                result = update_expiration(identifier, data)
            else:
                raise ValueError('Unknown action')
            if result['http_status'] < 300 and action in ('expiration-check', 'expiration-update') and not result.get('duplicate'):
                # Sensor readings are frequent. Recalculate outstanding demand
                # only when this transaction changed eligible physical stock.
                # External changes still require explicit reconciliation.
                current_physical = reservations.physical_snapshot()
                if current_physical != previous_physical:
                    reservations.reconcile(previous_physical=previous_physical)
            iris.sql.exec('COMMIT')
            return json.dumps(result)
        except Exception:
            iris.sql.exec('ROLLBACK')
            raise
    except (ValueError, TypeError, InvalidOperation, json.JSONDecodeError) as exc:
        return json.dumps({'http_status': 400, 'error': str(exc)})
