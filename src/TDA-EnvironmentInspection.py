"""Apply environmental inspection, repair and automatic losses once."""
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_UP
import importlib.util
import json
import random
import time
import uuid
import iris

RANDOM = random.SystemRandom()


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, '/opt/tda-python/' + filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def uid(prefix, value):
    return uuid.uuid5(uuid.NAMESPACE_URL, prefix + str(value)).hex


def review(event_id, payload, reason):
    payload['stage'], payload['reviewReason'] = 'REVIEW', reason
    query('UPDATE SC_Data.TDASimulationEvent SET Payload=? WHERE ID=?', json.dumps(payload, separators=(',', ':')), event_id)
    query('INSERT INTO SC_Data.TDAAlert (ID,AlertType,ProductID,Message,CreatedAt) VALUES (?,?,?,?,CURRENT_TIMESTAMP)', uuid.uuid4().hex, 'ENV_INSPECTION_REVIEW', payload.get('productId'), 'Environmental inspection ' + event_id + ' requires review: ' + reason + '.')
    return {'http_status': 200, 'processed': 1, 'eventId': str(event_id), 'stage': 'REVIEW'}


def cancel_allocations(run_id, inventory_id, stamp, block_time, snapshot):
    packages = query("SELECT p.ID,p.RunID,p.OrderID,p.SalesOrderLineID,p.Status,CAST(p.ReadyAt AS VARCHAR(40)) FROM SC_Data.TDAOrderPackage p JOIN SC_Data.TDAOrderPackageItem i ON i.PackageID=p.ID WHERE i.InventoryID=? AND p.Status IN ('PREPARING','READY')", inventory_id)
    packages = list({str(row[0]): row for row in packages}.values())
    if any(str(row[1]) != str(run_id) for row in packages):
        return False
    storage = load('tda_storage', 'TDA-StorageCosts.py')
    rate = storage.rate_from_snapshot(snapshot)
    for package, _, order, sales_line, status, ready_at in packages:
        if status == 'READY':
            if not ready_at:
                raise ValueError('Ready package has no ready time')
            reopened_at = max(datetime.fromisoformat(str(ready_at)), datetime.fromisoformat(str(block_time))).strftime('%Y-%m-%d %H:%M:%S.%f')
            for stock, quantity, weight in query('SELECT InventoryID,Quantity,UnitWeightKg FROM SC_Data.TDAOrderPackageItem WHERE PackageID=?', package):
                storage.open_segment(run_id, stock, quantity, weight, rate, reopened_at)
        sources = [str(package)] if sales_line else [str(package), str(order)]
        for source in sources:
            tasks = query("SELECT ID FROM SC_Data.TDAWarehouseTask WHERE RunID=? AND TaskType='PREPARATION' AND SourceID=? AND Status IN ('WAITING','ACTIVE','WORK_DONE')", run_id, source)
            for (task,) in tasks:
                if query('SELECT ID FROM SC_Data.TDATaskWork WHERE TaskID=? AND EndedAt IS NULL', task):
                    query('UPDATE SC_Data.TDATaskWork SET EndedAt=CAST(? AS TIMESTAMP) WHERE TaskID=? AND EndedAt IS NULL', stamp, task)
                query("UPDATE SC_Data.TDAWarehouseTask SET Status='CANCELLED' WHERE ID=?", task)
        query("UPDATE SC_Data.TDAOrderPackage SET Status='CANCELLED' WHERE ID=?", package)
    return True


def process(run_id):
    iris.sql.exec('START TRANSACTION')
    try:
        query('UPDATE SC_Data.TDAGameRun SET GameID=GameID WHERE ID=?', run_id)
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
        simulated = datetime.fromtimestamp(start) + timedelta(hours=(now-start)/speed)
        stamp = simulated.strftime('%Y-%m-%d %H:%M:%S.%f')
        events = query("SELECT ID,Payload FROM SC_Data.TDASimulationEvent WHERE RunID=? AND EventType='ENVIRONMENT_INSPECTION' AND Status='PENDING' ORDER BY ScheduledAt,ID", run_id)
        for event_id, raw in events:
            payload = json.loads(str(raw))
            stage = payload.get('stage', 'INSPECTION')
            if stage == 'REVIEW':
                continue
            task_type = {'INSPECTION': 'ENV_INSPECTION', 'REPAIR': 'ENV_REPAIR'}.get(stage)
            if not task_type:
                raise ValueError('Unknown environmental inspection stage')
            tasks = query('SELECT ID,Status FROM SC_Data.TDAWarehouseTask WHERE RunID=? AND TaskType=? AND SourceID=?', run_id, task_type, event_id)
            if not tasks or tasks[0][1] != 'WORK_DONE':
                continue
            scheduler = load('tda_work_scheduler', 'TDA-WorkScheduler.py')
            advanced = scheduler.advance_locked(run_id, simulated)
            if advanced['http_status'] != 200 or advanced.get('needsAttendance'):
                iris.sql.exec('COMMIT')
                return {'http_status': 200, 'processed': 0, 'waitingForWorkClock': True}
            env = load('tda_environment', 'TDA-Environment.py')
            reservations = load('tda_reservations', 'TDA-Reservations.py')
            env.lock()
            inventory_id, product = payload['inventoryId'], payload['productId']
            rows = query('SELECT productId,siteLocationId,quantity,quantityUom,locationNumber,lotNumber,CAST(expirationDate AS VARCHAR(32)),CAST(storageDate AS VARCHAR(32)),status FROM SC_Data.ProductInventory WHERE uid=?', inventory_id)
            blocks = query("SELECT ID,ReadingID,CAST(ChangedAt AS VARCHAR(40)) FROM SC_Data.TDAInventoryBlock WHERE InventoryID=? AND BlockType='ENVIRONMENT' AND Active=1", inventory_id)
            if not rows or rows[0][0] != product or not blocks or (blocks[0][1] and blocks[0][1] != payload.get('readingId')):
                result = review(event_id, payload, 'inventory or environmental block changed')
            elif stage == 'INSPECTION':
                actual_product, site, quantity, unit, cell, lot, expiry, stored, status = rows[0]
                try:
                    amount = Decimal(str(quantity))
                    original = Decimal(str(payload['quantity']))
                except Exception:
                    amount = original = Decimal(-1)
                provenance = query('SELECT ProductSupplierID,UnitWeightKg,UnitPrice,Currency FROM SC_Data.TDAInventoryProvenance WHERE InventoryID=?', inventory_id)
                if amount != original or not amount.is_finite() or amount <= 0 or amount != amount.to_integral_value() or amount > 100000 or str(unit).upper() != 'EACH' or not cell or not lot or not provenance or status not in (None, ''):
                    result = review(event_id, payload, 'stock quantity, unit, lot or provenance is unavailable or changed')
                elif not cancel_allocations(run_id, inventory_id, stamp, blocks[0][2], snapshot):
                    result = review(event_id, payload, 'stock is allocated to another simultaneous game')
                else:
                    association, weight, price, currency = provenance[0]
                    weight, price = Decimal(str(weight)), Decimal(str(price))
                    if not weight.is_finite() or weight <= 0 or not price.is_finite() or price < 0 or not currency:
                        raise ValueError('Invalid inventory valuation or weight')
                    settings = json.loads(str(snapshot))['settings']
                    loss_probability = Decimal(str(settings['HUMIDITY_LOSS_PROBABILITY']['value']))
                    repair_probability = Decimal(str(settings['HUMIDITY_REPAIR_PROBABILITY']['value']))
                    if not loss_probability.is_finite() or not repair_probability.is_finite() or loss_probability < 0 or repair_probability < 0 or loss_probability + repair_probability > 1:
                        raise ValueError('Invalid environmental outcome probabilities')
                    loss_threshold = int(loss_probability * 100000000)
                    repair_threshold = int((loss_probability + repair_probability) * 100000000)
                    good = repair = lost = 0
                    for _ in range(int(amount)):
                        draw = RANDOM.randrange(100000000)
                        if draw < loss_threshold:
                            lost += 1
                        elif draw < repair_threshold:
                            repair += 1
                        else:
                            good += 1
                    expired_repair = repair if expiry and datetime.fromisoformat(str(expiry)).date() < simulated.date() else 0
                    repair -= expired_repair
                    previous = reservations.physical_snapshot()
                    storage = load('tda_storage', 'TDA-StorageCosts.py')
                    rate = storage.rate_from_snapshot(snapshot)
                    storage.close(run_id, inventory_id, amount, stamp, 'ENV_INSPECTION', event_id)
                    unit_rows = query('SELECT ID FROM SC_Data.UnitOfMeasure WHERE UPPER(Code)=?', 'EACH')
                    if not unit_rows:
                        raise ValueError('EACH unit is missing')
                    for reason, count in (('ENVIRONMENT_DAMAGE', lost), ('ENV_REPAIR_EXPIRED', expired_repair)):
                        if count:
                            loss_id = uid('tda-environment-loss:' + reason + ':', event_id)
                            query('INSERT INTO SC_Data.InventoryLoss (uid,inventoryRecordId,productId,locationId,quantity,unitOfMeasureId,occurredAt,reason) VALUES (?,?,?,?,?,?,CAST(? AS TIMESTAMP),?)', loss_id, inventory_id, product, site, count, unit_rows[0][0], stamp, reason)
                    if lost or expired_repair:
                        env.alert('ENVIRONMENT_LOSS', product, 'Environmental inspection ' + str(event_id) + ' recorded ' + str(lost + expired_repair) + ' lost items.')
                    query('UPDATE SC_Data.ProductInventory SET quantity=? WHERE uid=?', str(repair), inventory_id)
                    good_id = None
                    if good:
                        good_id = uid('tda-environment-good:', event_id)
                        expiry_expr = 'CAST(? AS TIMESTAMP)' if expiry else 'NULL'
                        storage_expr = 'CAST(? AS TIMESTAMP)' if stored else 'NULL'
                        values = [good_id, product, site, str(good), 'EACH', 'EACH', cell, lot]
                        if expiry:
                            values.append(str(expiry))
                        if stored:
                            values.append(str(stored))
                        query('INSERT INTO SC_Data.ProductInventory (uid,productId,siteLocationId,quantity,quantityUom,quantityReserved,quantityReservedUom,locationNumber,lotNumber,expirationDate,storageDate) VALUES (?,?,?,?,?,0,?,?,?,' + expiry_expr + ',' + storage_expr + ')', *values)
                        query('INSERT INTO SC_Data.TDAInventoryProvenance (InventoryID,ProductSupplierID,UnitWeightKg,UnitPrice,Currency,Source,SourceInventoryID) VALUES (?,?,?,?,?,?,?)', good_id, association, str(weight), str(price), currency, 'ENV_SPLIT', inventory_id)
                        independent = query("SELECT BlockType,Reason,ReadingID FROM SC_Data.TDAInventoryBlock WHERE InventoryID=? AND Active=1 AND BlockType<>'ENVIRONMENT'", inventory_id)
                        for block_type, reason, reading in independent:
                            env.set_block(good_id, product, block_type, True, reason, stamp, reading or None)
                        if not expiry or datetime.fromisoformat(str(expiry)).date() < simulated.date():
                            env.set_block(good_id, product, 'EXPIRATION', True, 'MISSING_EXPIRATION' if not expiry else 'EXPIRED', stamp)
                    if good:
                        storage.open_segment(run_id, good_id, good, weight, rate, stamp)
                    if repair:
                        storage.open_segment(run_id, inventory_id, repair, weight, rate, stamp)
                    if not expiry:
                        env.set_block(inventory_id, product, 'EXPIRATION', True, 'MISSING_EXPIRATION', stamp)
                    payload.update({'quantityGood': good, 'quantityRepair': repair, 'quantityLost': lost,
                                    'quantityRepairExpired': expired_repair, 'goodInventoryId': good_id,
                                    'unitPrice': str(price), 'currency': str(currency), 'inspectionCompletedAt': stamp})
                    if repair:
                        task_weight = (weight * repair).quantize(Decimal('.001'), rounding=ROUND_UP)
                        if task_weight >= Decimal('1000000000000000'):
                            raise ValueError('Environmental repair weight is too large')
                        task_id = uid('tda-environment-repair:', event_id)
                        query('INSERT INTO SC_Data.TDAWarehouseTask (ID,RunID,RequestID,TaskType,SourceID,WeightKg,CompletedKg,ProgressFine,Status,CreatedAt) VALUES (?,?,?,?,?,?,0,0,?,CAST(? AS TIMESTAMP))', task_id, run_id, 'auto-' + task_id, 'ENV_REPAIR', event_id, str(task_weight), 'WAITING', stamp)
                        payload['stage'] = 'REPAIR'
                        query('UPDATE SC_Data.TDASimulationEvent SET Payload=? WHERE ID=?', json.dumps(payload, separators=(',', ':')), event_id)
                    else:
                        task_id = None
                        env.set_block(inventory_id, product, 'ENVIRONMENT', False, 'INSPECTED', stamp, payload.get('readingId'))
                        payload['stage'] = 'COMPLETE'
                        query("UPDATE SC_Data.TDASimulationEvent SET Status='COMPLETED',Payload=? WHERE ID=?", json.dumps(payload, separators=(',', ':')), event_id)
                    reservations.reconcile(previous)
                    result = {'http_status': 200, 'processed': 1, 'eventId': str(event_id), 'stage': payload['stage'],
                              'good': good, 'repair': repair, 'lost': lost, 'repairExpired': expired_repair,
                              'goodInventoryId': good_id, 'repairTaskId': task_id}
            else:
                quantity = Decimal(str(rows[0][2]))
                if quantity != Decimal(str(payload.get('quantityRepair', -1))):
                    result = review(event_id, payload, 'repair stock quantity changed')
                else:
                    previous = reservations.physical_snapshot()
                    expiry = rows[0][6]
                    if not expiry or datetime.fromisoformat(str(expiry)).date() < simulated.date():
                        env.set_block(inventory_id, product, 'EXPIRATION', True, 'MISSING_EXPIRATION' if not expiry else 'EXPIRED', stamp)
                    env.set_block(inventory_id, product, 'ENVIRONMENT', False, 'REPAIRED', stamp, payload.get('readingId'))
                    payload['stage'], payload['repairCompletedAt'] = 'COMPLETE', stamp
                    query("UPDATE SC_Data.TDASimulationEvent SET Status='COMPLETED',Payload=? WHERE ID=?", json.dumps(payload, separators=(',', ':')), event_id)
                    reservations.reconcile(previous)
                    result = {'http_status': 200, 'processed': 1, 'eventId': str(event_id), 'stage': 'COMPLETE', 'repaired': str(quantity)}
            iris.sql.exec('COMMIT')
            return result
        iris.sql.exec('COMMIT')
        return {'http_status': 200, 'processed': 0}
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise
