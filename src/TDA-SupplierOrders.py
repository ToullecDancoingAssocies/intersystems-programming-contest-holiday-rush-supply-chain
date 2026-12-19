"""Schedule an SCO purchase order without claiming a supplier was contacted."""
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
import json
import re
import time
import uuid
import iris


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


def schedule(run_id, body, user):
    try:
        data = json.loads(body)
        if not isinstance(data, dict):
            raise ValueError('JSON object required')
        request_id = data.get('requestId')
        product = data.get('productId')
        supplier = data.get('supplierId')
        unit = data.get('unit')
        if not isinstance(request_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', request_id):
            raise ValueError('Invalid requestId')
        if any(not isinstance(value, str) or not value.strip() or len(value) > limit
               for value, limit in ((product, 256), (supplier, 256), (unit, 32))):
            raise ValueError('productId, supplierId and unit are required')
        if isinstance(data.get('quantity'), bool):
            raise ValueError('Invalid quantity')
        quantity = Decimal(str(data.get('quantity')))
        if not quantity.is_finite() or quantity <= 0 or quantity >= Decimal('1000000000000000') or quantity.as_tuple().exponent < -3:
            raise ValueError('quantity must be positive with at most three decimal places')
        scheduled = datetime.fromisoformat(data.get('scheduledAt', ''))
        if scheduled.tzinfo is not None or scheduled.microsecond:
            raise ValueError('scheduledAt must be simulated local time to the second')
        scheduled_text = scheduled.strftime('%Y-%m-%d %H:%M:%S')
        key = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-supplier-order:' + run_id + ':' + request_id).hex
        event_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-supplier-event:' + run_id + ':' + request_id).hex
        request = {'requestId': request_id, 'productId': product, 'supplierId': supplier,
                   'unit': unit.upper(), 'quantity': str(quantity.normalize()), 'scheduledAt': scheduled_text}
        # A committed request remains replayable even after reference data changes.
        previous = query('SELECT Payload FROM SC_Data.TDASimulationEvent WHERE ID=? AND RunID=? AND EventType=?', event_id, run_id, 'SUPPLIER_ORDER')
        if previous:
            if json.loads(str(previous[0][0])).get('request') != request:
                return {'http_status': 409, 'error': 'requestId already used with different content'}
            return {'http_status': 200, 'orderId': key, 'eventId': event_id, 'duplicate': True}
        if not query('SELECT uid FROM SC_Data.Product WHERE uid=?', product) or not query('SELECT uid FROM SC_Data.Supplier WHERE uid=?', supplier):
            raise ValueError('Unknown product or supplier')
        if not query('SELECT Code FROM SC_Data.UnitOfMeasure WHERE Code=?', unit):
            raise ValueError('Unknown unit')
        associations = query('SELECT uid,leadTime,leadTimeUnit,unitPrice,currency,unitOfMeasure FROM SC_Data.ProductSupplier WHERE productId=? AND supplierId=?', product, supplier)
        if len(associations) != 1:
            raise ValueError('Expected exactly one product-supplier association')
        association_id, lead, lead_unit, price, currency, association_unit = associations[0]
        run = query('SELECT StartedEpoch,DurationSeconds,HourSeconds FROM SC_Data.TDAGameRun WHERE ID=?', run_id)
        if not run:
            return {'http_status': 404, 'error': 'Game run not found'}
        start, duration, speed = map(float, run[0])
        now = time.time()
        simulated_start = datetime.fromtimestamp(start)
        simulated_now = simulated_start + timedelta(hours=(now-start)/speed)
        simulated_end = simulated_start + timedelta(hours=duration/speed)
        iris.sql.exec('START TRANSACTION')
        try:
            query('UPDATE SC_Data.TDAGameRun SET GameID=GameID WHERE ID=?', run_id)
            existing = query('SELECT Payload FROM SC_Data.TDASimulationEvent WHERE ID=? AND RunID=? AND EventType=?', event_id, run_id, 'SUPPLIER_ORDER')
            if existing:
                previous = json.loads(str(existing[0][0]))
                iris.sql.exec('COMMIT')
                if previous.get('request') != request:
                    return {'http_status': 409, 'error': 'requestId already used with different content'}
                return {'http_status': 200, 'orderId': key, 'eventId': event_id, 'duplicate': True}
            # Recheck the deadline after acquiring the lock.
            now = time.time()
            if not start <= now <= start + duration or scheduled > simulated_end or simulated_start + timedelta(hours=(now-start)/speed) > scheduled:
                iris.sql.exec('ROLLBACK')
                return {'http_status': 409, 'error': 'Scheduled time has passed'}
            reference_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-run-supplier-reference:' + run_id + ':' + str(association_id)).hex
            frozen = query("SELECT Payload FROM SC_Data.TDASimulationEvent WHERE ID=? AND RunID=? AND EventType='SUPPLIER_REFERENCE' AND Status='SNAPSHOT'", reference_id, run_id)
            if not frozen:
                iris.sql.exec('ROLLBACK')
                return {'http_status': 409, 'error': 'This game has no frozen supplier reference; start a new game'}
            reference = json.loads(str(frozen[0][0]))
            if reference.get('productId') != product or reference.get('supplierId') != supplier:
                raise ValueError('Frozen product-supplier association does not match')
            lead, lead_unit = reference.get('leadTime'), reference.get('leadTimeUnit')
            price, currency = reference.get('unitPrice'), reference.get('currency')
            association_unit, weight = reference.get('unit'), reference.get('unitWeightKg')
            if association_unit and str(association_unit).upper() != unit.upper():
                raise ValueError('Product-supplier unit does not match the order unit')
            if weight not in (None, '') and (not Decimal(str(weight)).is_finite() or Decimal(str(weight)) <= 0):
                raise ValueError('Invalid supplier unit weight')
            site = 'LOC-WARE-001'
            if not query('SELECT uid FROM SC_Data.Location WHERE uid=?', site):
                raise ValueError('Warehouse location is missing')
            payload = json.dumps({'request': request, 'orderId': key, 'createdBy': user,
                                  'reference': {'leadTime': None if lead in (None, '') else str(lead),
                                                'leadTimeUnit': lead_unit or None, 'unitPrice': None if price in (None, '') else str(price),
                                                'currency': currency or None, 'associationId': str(association_id),
                                                'unitWeightKg': None if weight in (None, '') else str(weight)}}, ensure_ascii=False, separators=(',', ':'))
            query('INSERT INTO SC_Data.PurchaseOrder (uid,supplierId,orderStatus,shipToLocationId) VALUES (?,?,?,?)', key, supplier, 'Draft', site)
            query('INSERT INTO SC_Data.PurchaseOrderLine (uid,purchaseOrderId,lineNumber,productId,quantity,unitOfMeasure,status,shipToLocationId) VALUES (?,?,?,?,?,?,?,?)', key + '-1', key, '1', product, str(quantity), unit.upper(), 'Draft', site)
            query('INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES (?,?,?,CAST(? AS TIMESTAMP),?,?)', event_id, run_id, 'SUPPLIER_ORDER', scheduled_text, 'PENDING', payload)
            iris.sql.exec('COMMIT')
        except Exception:
            iris.sql.exec('ROLLBACK')
            raise
        return {'http_status': 201, 'orderId': key, 'eventId': event_id, 'status': 'PENDING',
                'scheduledAt': scheduled_text, 'supplierContacted': False, 'duplicate': False,
                'priceKnown': price not in (None, '') and currency not in (None, ''),
                'weightKnown': weight not in (None, '')}
    except (ValueError, TypeError, InvalidOperation, OverflowError, json.JSONDecodeError) as exc:
        return {'http_status': 400, 'error': str(exc)}
