"""Turn due simulated supplier arrivals into SCO shipments waiting for reception."""
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_UP
import json
import time
import uuid
import iris


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


def process(run_id):
    iris.sql.exec('START TRANSACTION')
    try:
        # Serialize arrival, dispatch and shift updates for this run.
        query('UPDATE SC_Data.TDAGameRun SET GameID=GameID WHERE ID=?', run_id)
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
        events = query("SELECT ID,Payload,CAST(ScheduledAt AS VARCHAR(32)) FROM SC_Data.TDASimulationEvent WHERE RunID=? AND EventType='SUPPLIER_DELIVERY' AND Status='PENDING' AND ScheduledAt<=CAST(? AS TIMESTAMP) ORDER BY ScheduledAt,ID",
                       run_id, simulated_now.strftime('%Y-%m-%d %H:%M:%S'))
        if not events:
            iris.sql.exec('COMMIT')
            return {'http_status': 200, 'processed': 0}
        event_id, raw, arrival = events[0]
        event = json.loads(str(raw))
        order_id = event['orderId']
        orders = query('SELECT supplierId,shipToLocationId,orderStatus FROM SC_Data.PurchaseOrder WHERE uid=?', order_id)
        lines = query('SELECT uid,lineNumber,productId,quantity,unitOfMeasure FROM SC_Data.PurchaseOrderLine WHERE purchaseOrderId=? ORDER BY lineNumber', order_id)
        if not orders or not lines:
            raise ValueError('Supplier arrival references an incomplete purchase order')
        supplier, site, status = orders[0]
        if str(status).upper() != 'OPEN':
            raise ValueError('Supplier arrival references a purchase order that is not open')
        if not query('SELECT uid FROM SC_Data.Supplier WHERE uid=?', supplier) or not query('SELECT uid FROM SC_Data.Location WHERE uid=?', site):
            raise ValueError('Supplier arrival references an unknown supplier or warehouse')
        shipment_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-inbound-shipment:' + str(event_id)).hex
        query('INSERT INTO SC_Data.SupplyShipment (uid,supplierId,destinationLocationId,status,actualTimeOfArrival) VALUES (?,?,?,?,CAST(? AS TIMESTAMP))',
              shipment_id, supplier, site, 'Arrived', str(arrival))
        for index, (line_id, line_number, product, quantity, unit) in enumerate(lines, 1):
            if not product or quantity is None or not Decimal(str(quantity)).is_finite() or Decimal(str(quantity)) <= 0 or not unit or not query('SELECT uid FROM SC_Data.Product WHERE uid=?', product):
                raise ValueError('Supplier arrival has an incomplete purchase order line')
            query('INSERT INTO SC_Data.SupplyShipmentLine (uid,supplyShipmentId,lineNumber,purchaseOrderId,purchaseOrderLineId,purchaseOrderLineNumber,productId,quantityShipped,unitOfMeasure) VALUES (?,?,?,?,?,?,?,?,?)',
                  shipment_id + '-' + str(index), shipment_id, str(index), order_id, line_id, line_number, product, str(quantity), unit)
        event['shipmentId'] = shipment_id
        query('UPDATE SC_Data.TDASimulationEvent SET Status=?,Payload=? WHERE ID=?', 'COMPLETED', json.dumps(event, separators=(',', ':')), event_id)
        waiting_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-receiving-wait:' + str(event_id)).hex
        references = query("SELECT Payload FROM SC_Data.TDASimulationEvent WHERE ID=? AND RunID=? AND EventType='SUPPLIER_ORDER'", event['supplierEventId'], run_id)
        reference = json.loads(str(references[0][0])).get('reference', {}) if references else {}
        unit_weight = reference.get('unitWeightKg')
        total_weight = None
        if unit_weight not in (None, '') and len(lines) == 1:
            unit_weight = Decimal(str(unit_weight))
            if unit_weight.is_finite() and unit_weight > 0:
                total_weight = sum((Decimal(str(line[3])) * unit_weight for line in lines), Decimal(0)).quantize(Decimal('0.001'), rounding=ROUND_UP)
                if total_weight >= Decimal('1000000000000000'):
                    total_weight = None
        waiting = json.dumps({'shipmentId': shipment_id, 'orderId': order_id, 'arrivalEventId': event_id,
                              'workStatus': 'WAITING' if total_weight is not None else 'NEEDS_WEIGHT'}, separators=(',', ':'))
        query('INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES (?,?,?,CAST(? AS TIMESTAMP),?,?)',
              waiting_id, run_id, 'RECEIVING_WAIT', str(arrival), 'PENDING', waiting)
        task_id = None
        if total_weight is not None:
            task_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-auto-receiving-task:' + waiting_id).hex
            # The worker may start no earlier than processing time, even if the actor
            # was polled after the scheduled arrival.
            created_at = simulated_now.strftime('%Y-%m-%d %H:%M:%S.%f')
            query('INSERT INTO SC_Data.TDAWarehouseTask (ID,RunID,RequestID,TaskType,SourceID,WeightKg,CompletedKg,ProgressFine,Status,CreatedAt) VALUES (?,?,?,?,?,?,0,0,?,CAST(? AS TIMESTAMP))',
                  task_id, run_id, 'auto-' + waiting_id, 'RECEIVING', waiting_id, str(total_weight), 'WAITING', created_at)
        else:
            query('INSERT INTO SC_Data.TDAAlert (ID,AlertType,ProductID,Message,CreatedAt) VALUES (?,?,NULL,?,CURRENT_TIMESTAMP)', uuid.uuid4().hex, 'RECEIVING_WEIGHT_MISSING', 'Supplier shipment ' + shipment_id + ' arrived but its receiving work needs a valid snapshotted weight.')
        iris.sql.exec('COMMIT')
        return {'http_status': 200, 'processed': 1, 'orderId': order_id, 'shipmentId': shipment_id,
                'arrivedAt': str(arrival), 'waitingEventId': waiting_id, 'workTaskId': task_id, 'stockChanged': False}
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise
