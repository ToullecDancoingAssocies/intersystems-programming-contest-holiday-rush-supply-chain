"""Record Sam-confirmed expiration losses against SCO inventory."""
from datetime import date
from decimal import Decimal, InvalidOperation
import importlib.util
import json
import re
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
        loss_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-expiration-loss:' + inventory_id + ':' + request_id).hex
        iris.sql.exec('START TRANSACTION')
        try:
            # Use the same lock as reservation reconciliation before stock reads.
            if not query('SELECT ID FROM SC_Data.TDAReservationControl WHERE ID=?', 'GLOBAL'):
                query('INSERT INTO SC_Data.TDAReservationControl (ID,Revision) VALUES (?,0)', 'GLOBAL')
            query('UPDATE SC_Data.TDAReservationControl SET Revision=Revision+1 WHERE ID=?', 'GLOBAL')
            existing = query('SELECT inventoryRecordId,quantity,CAST(occurredAt AS VARCHAR(32)),reason FROM SC_Data.InventoryLoss WHERE uid=?', loss_id)
            if existing:
                record, previous_quantity, occurred, reason = existing[0]
                iris.sql.exec('COMMIT')
                if str(record) != inventory_id or Decimal(str(previous_quantity)) != quantity or str(occurred)[:10] != as_of.isoformat() or reason != 'EXPIRATION':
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
            blocks = query("SELECT ID FROM SC_Data.TDAInventoryBlock WHERE InventoryID=? AND BlockType='EXPIRATION' AND Active=1", inventory_id)
            if not blocks:
                iris.sql.exec('ROLLBACK')
                return {'http_status': 409, 'error': 'Expiration check must block the inventory first'}
            if physical is None or quantity > Decimal(str(physical)):
                iris.sql.exec('ROLLBACK')
                return {'http_status': 409, 'error': 'Loss exceeds physical quantity'}
            units = query('SELECT ID FROM SC_Data.UnitOfMeasure WHERE UPPER(Code)=?', str(unit or '').upper())
            if not units:
                raise ValueError('Inventory unit is missing or unknown')
            spec = importlib.util.spec_from_file_location('tda_reservations', '/opt/tda-python/TDA-Reservations.py')
            reservations = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(reservations)
            previous_physical = reservations.physical_snapshot()
            query('UPDATE SC_Data.ProductInventory SET quantity=quantity-? WHERE uid=?', str(quantity), inventory_id)
            query('INSERT INTO SC_Data.InventoryLoss (uid,inventoryRecordId,productId,locationId,quantity,unitOfMeasureId,occurredAt,reason) VALUES (?,?,?,?,?,?,CAST(? AS TIMESTAMP),?)',
                  loss_id, inventory_id, product, site, str(quantity), units[0][0], as_of.isoformat() + ' 00:00:00', 'EXPIRATION')
            reservations.reconcile(previous_physical)
            iris.sql.exec('COMMIT')
        except Exception:
            iris.sql.exec('ROLLBACK')
            raise
        return {'http_status': 201, 'lossId': loss_id, 'inventoryId': inventory_id,
                'quantity': str(quantity), 'duplicate': False, 'valuationRecorded': False}
    except (ValueError, TypeError, InvalidOperation, json.JSONDecodeError, OverflowError) as exc:
        return {'http_status': 400, 'error': str(exc)}
