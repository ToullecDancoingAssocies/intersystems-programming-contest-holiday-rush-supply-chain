"""Record Sam-confirmed expiration losses against SCO inventory."""
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
import importlib.util
import json
import re
import time
import uuid
import iris


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


def confirm(inventory_id, body):
    try:
        data = json.loads(body)
        if not isinstance(data, dict):
            raise ValueError('JSON object required')
        request_id = data.get('requestId')
        if not isinstance(request_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', request_id):
            raise ValueError('Invalid requestId')
        if not isinstance(inventory_id, str) or not inventory_id or len(inventory_id) > 256:
            raise ValueError('Invalid inventoryId')
        if isinstance(data.get('quantity'), bool):
            raise ValueError('Invalid quantity')
        quantity = Decimal(str(data.get('quantity')))
        if not quantity.is_finite() or quantity <= 0 or quantity >= Decimal('1000000000000000') or quantity.as_tuple().exponent < -3:
            raise ValueError('quantity must be positive with at most three decimal places')
        as_of = date.fromisoformat(data.get('asOf', ''))
        run_id = data.get('runId')
        if run_id is not None and (not isinstance(run_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', run_id)):
            raise ValueError('Invalid runId')
        loss_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-expiration-loss:' + inventory_id + ':' + request_id).hex
        iris.sql.exec('START TRANSACTION')
        try:
            run = None
            if run_id:
                rows = query('SELECT StartedEpoch,DurationSeconds,HourSeconds,SettingsSnapshot FROM SC_Data.TDAGameRun WHERE ID=?', run_id)
                if not rows:
                    iris.sql.exec('ROLLBACK')
                    return {'http_status': 404, 'error': 'Game run not found'}
                query('UPDATE SC_Data.TDAGameRun SET GameID=GameID WHERE ID=?', run_id)
                run = query('SELECT StartedEpoch,DurationSeconds,HourSeconds,SettingsSnapshot FROM SC_Data.TDAGameRun WHERE ID=?', run_id)[0]
            # Use the same lock as reservation reconciliation before stock reads.
            if not query('SELECT ID FROM SC_Data.TDAReservationControl WHERE ID=?', 'GLOBAL'):
                query('INSERT INTO SC_Data.TDAReservationControl (ID,Revision) VALUES (?,0)', 'GLOBAL')
            query('UPDATE SC_Data.TDAReservationControl SET Revision=Revision+1 WHERE ID=?', 'GLOBAL')
            existing = query('SELECT inventoryRecordId,quantity,CAST(occurredAt AS VARCHAR(32)),reason FROM SC_Data.InventoryLoss WHERE uid=?', loss_id)
            if existing:
                record, previous_quantity, occurred, reason = existing[0]
                scoped_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-scoped-expiration-loss:' + loss_id).hex
                scoped = query("SELECT RunID FROM SC_Data.TDASimulationEvent WHERE ID=? AND EventType='EXPIRATION_LOSS'", scoped_id)
                iris.sql.exec('COMMIT')
                if str(record) != inventory_id or Decimal(str(previous_quantity)) != quantity or str(occurred)[:10] != as_of.isoformat() or reason != 'EXPIRATION' or (run_id and (not scoped or str(scoped[0][0]) != run_id)):
                    return {'http_status': 409, 'error': 'requestId already used with different content'}
                return {'http_status': 200, 'lossId': loss_id, 'duplicate': True}
            stock = query('SELECT productId,siteLocationId,quantity,quantityUom,CAST(expirationDate AS VARCHAR(32)) FROM SC_Data.ProductInventory WHERE uid=?', inventory_id)
            if not stock:
                iris.sql.exec('ROLLBACK')
                return {'http_status': 404, 'error': 'Inventory not found'}
            product, site, physical, unit, expiry = stock[0]
            if not expiry or date.fromisoformat(str(expiry)[:10]) >= as_of:
                iris.sql.exec('ROLLBACK')
                return {'http_status': 409, 'error': 'Goods are not known to be expired on that date'}
            blocks = query("SELECT ID,CAST(ChangedAt AS VARCHAR(40)) FROM SC_Data.TDAInventoryBlock WHERE InventoryID=? AND BlockType='EXPIRATION' AND Active=1", inventory_id)
            if not blocks:
                iris.sql.exec('ROLLBACK')
                return {'http_status': 409, 'error': 'Expiration check must block the inventory first'}
            if physical is None or quantity > Decimal(str(physical)):
                iris.sql.exec('ROLLBACK')
                return {'http_status': 409, 'error': 'Loss exceeds physical quantity'}
            holds = query("SELECT p.ID,p.RunID FROM SC_Data.TDAOrderPackage p JOIN SC_Data.TDAOrderPackageItem i ON i.PackageID=p.ID WHERE i.InventoryID=? AND p.Status IN ('PREPARING','READY')", inventory_id)
            occurred = as_of.isoformat() + ' 00:00:00'
            if run:
                started, duration, speed, snapshot = run
                started, duration, speed = float(started), float(duration), float(speed)
                now = time.time()
                if not started <= now <= started + duration:
                    iris.sql.exec('ROLLBACK')
                    return {'http_status': 409, 'error': 'Game is not active'}
                simulated = datetime.fromtimestamp(started) + timedelta(hours=(now-started)/speed)
                if simulated.date() != as_of:
                    iris.sql.exec('ROLLBACK')
                    return {'http_status': 409, 'error': 'asOf must be the current simulated game date'}
                occurred = simulated.strftime('%Y-%m-%d %H:%M:%S.%f')
                if holds:
                    if any(str(row[1]) != run_id for row in holds):
                        iris.sql.exec('ROLLBACK')
                        return {'http_status': 409, 'error': 'Inventory is allocated to another game'}
                    scheduler_spec = importlib.util.spec_from_file_location('tda_scheduler', '/opt/tda-python/TDA-WorkScheduler.py')
                    scheduler = importlib.util.module_from_spec(scheduler_spec)
                    scheduler_spec.loader.exec_module(scheduler)
                    progress = scheduler.advance_locked(run_id, simulated)
                    if progress['http_status'] != 200 or progress.get('needsAttendance'):
                        iris.sql.exec('ROLLBACK')
                        return {'http_status': 409, 'error': 'Work clock requires attendance recovery'}
                    inspection_spec = importlib.util.spec_from_file_location('tda_inspection', '/opt/tda-python/TDA-EnvironmentInspection.py')
                    inspection = importlib.util.module_from_spec(inspection_spec)
                    inspection_spec.loader.exec_module(inspection)
                    if not inspection.cancel_allocations(run_id, inventory_id, occurred, blocks[0][1], snapshot):
                        iris.sql.exec('ROLLBACK')
                        return {'http_status': 409, 'error': 'Inventory is allocated to another game'}
                storage_spec = importlib.util.spec_from_file_location('tda_storage', '/opt/tda-python/TDA-StorageCosts.py')
                storage = importlib.util.module_from_spec(storage_spec)
                storage_spec.loader.exec_module(storage)
                storage.close(run_id, inventory_id, quantity, occurred, 'EXPIRATION_LOSS', loss_id)
            elif holds:
                iris.sql.exec('ROLLBACK')
                return {'http_status': 409, 'error': 'runId is required when stock is allocated to packages'}
            units = query('SELECT ID FROM SC_Data.UnitOfMeasure WHERE UPPER(Code)=?', str(unit or '').upper())
            if not units:
                raise ValueError('Inventory unit is missing or unknown')
            spec = importlib.util.spec_from_file_location('tda_reservations', '/opt/tda-python/TDA-Reservations.py')
            reservations = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(reservations)
            previous_physical = reservations.physical_snapshot()
            query('UPDATE SC_Data.ProductInventory SET quantity=quantity-? WHERE uid=?', str(quantity), inventory_id)
            query('INSERT INTO SC_Data.InventoryLoss (uid,inventoryRecordId,productId,locationId,quantity,unitOfMeasureId,occurredAt,reason) VALUES (?,?,?,?,?,?,CAST(? AS TIMESTAMP),?)',
                  loss_id, inventory_id, product, site, str(quantity), units[0][0], occurred, 'EXPIRATION')
            valuation = query('SELECT UnitPrice,Currency FROM SC_Data.TDAInventoryProvenance WHERE InventoryID=?', inventory_id)
            valuation_known = bool(valuation and valuation[0][0] not in (None, '') and valuation[0][1] == 'USD')
            if run_id:
                scoped_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-scoped-expiration-loss:' + loss_id).hex
                payload = json.dumps({'lossId': loss_id, 'inventoryId': inventory_id, 'quantity': str(quantity), 'occurredAt': occurred,
                                      'unitPrice': str(valuation[0][0]) if valuation_known else None,
                                      'currency': 'USD' if valuation_known else None}, separators=(',', ':'))
                query('INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES (?,?,?,CAST(? AS TIMESTAMP),?,?)', scoped_id, run_id, 'EXPIRATION_LOSS', occurred, 'COMPLETED', payload)
            reservations.reconcile(previous_physical)
            iris.sql.exec('COMMIT')
        except Exception:
            iris.sql.exec('ROLLBACK')
            raise
        return {'http_status': 201, 'lossId': loss_id, 'inventoryId': inventory_id,
                'quantity': str(quantity), 'duplicate': False, 'valuationRecorded': bool(run_id and valuation_known)}
    except (ValueError, TypeError, InvalidOperation, json.JSONDecodeError, OverflowError) as exc:
        return {'http_status': 400, 'error': str(exc)}
