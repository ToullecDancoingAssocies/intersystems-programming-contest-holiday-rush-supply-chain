"""Advance supplier receiving after recorded warehouse work, transactionally."""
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


def identifier(prefix, source):
    return uuid.uuid5(uuid.NAMESPACE_URL, prefix + str(source)).hex


def add_task(run_id, source_id, kind, weight, created):
    uid = identifier('tda-inbound-' + kind + ':', source_id)
    value = Decimal(str(weight)).quantize(Decimal('.001'), rounding=ROUND_UP)
    if not value.is_finite() or value <= 0 or value >= Decimal('1000000000000000'):
        raise ValueError('Invalid inbound task weight')
    query('INSERT INTO SC_Data.TDAWarehouseTask (ID,RunID,RequestID,TaskType,SourceID,WeightKg,CompletedKg,ProgressFine,Status,CreatedAt) VALUES (?,?,?,?,?,?,0,0,?,CAST(? AS TIMESTAMP))', uid, run_id, 'auto-' + uid, kind, source_id, str(value), 'WAITING', created)
    return uid


def inventory(uid, product, site, cell, quantity, lot, expiry, stored, reference):
    query('INSERT INTO SC_Data.ProductInventory (uid,productId,siteLocationId,quantity,quantityUom,quantityReserved,quantityReservedUom,locationNumber,lotNumber,expirationDate,storageDate) VALUES (?,?,?,?,?,0,?,?,?,CAST(? AS TIMESTAMP),CAST(? AS TIMESTAMP))', uid, product, site, str(quantity), 'EACH', 'EACH', cell, lot, expiry, stored)
    query('INSERT INTO SC_Data.TDAInventoryProvenance (InventoryID,ProductSupplierID,UnitWeightKg,UnitPrice,Currency,Source,SourceInventoryID) VALUES (?,?,?,?,?,?,NULL)', uid, reference['associationId'], reference['unitWeightKg'], reference['unitPrice'], reference['currency'], 'SIM_SUPPLIER')


def review(event_id, payload, reason):
    payload['stage'] = 'REVIEW'
    payload['reviewReason'] = reason
    query('UPDATE SC_Data.TDASimulationEvent SET Payload=? WHERE ID=?', json.dumps(payload, separators=(',', ':')), event_id)
    query('INSERT INTO SC_Data.TDAAlert (ID,AlertType,ProductID,Message,CreatedAt) VALUES (?,?,NULL,?,CURRENT_TIMESTAMP)', uuid.uuid4().hex, 'RECEIVING_REVIEW', 'Supplier receiving ' + event_id + ' requires review: ' + reason + '.')
    return {'http_status': 200, 'processed': 1, 'stage': 'REVIEW', 'eventId': event_id}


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
        simulated_now = datetime.fromtimestamp(start) + timedelta(hours=(now-start)/speed)
        stamp = simulated_now.strftime('%Y-%m-%d %H:%M:%S.%f')
        events = query("SELECT ID,Payload FROM SC_Data.TDASimulationEvent WHERE RunID=? AND EventType='RECEIVING_WAIT' AND Status='PENDING' ORDER BY ScheduledAt,ID", run_id)
        for event_id, raw in events:
            payload = json.loads(str(raw))
            stage = payload.get('stage', 'RECEIVING')
            if stage == 'REVIEW':
                continue
            task_type = {'RECEIVING': 'RECEIVING', 'REPAIR': 'RECEIVING_REPAIR', 'PUTAWAY': 'PUTAWAY'}.get(stage)
            if not task_type:
                raise ValueError('Unknown receiving stage')
            tasks = query('SELECT ID,Status FROM SC_Data.TDAWarehouseTask WHERE RunID=? AND TaskType=? AND SourceID=?', run_id, task_type, event_id)
            if not tasks or tasks[0][1] != 'WORK_DONE':
                continue
            env = load('tda_environment', 'TDA-Environment.py')
            reservations = load('tda_reservations', 'TDA-Reservations.py')
            env.lock()
            if stage == 'RECEIVING':
                # Manual receipt requests take the same shipment lock first.
                query('UPDATE SC_Data.SupplyShipment SET uid=uid WHERE uid=?', payload['shipmentId'])
                delivery = query("SELECT Payload,CAST(ScheduledAt AS VARCHAR(32)) FROM SC_Data.TDASimulationEvent WHERE ID=? AND EventType='SUPPLIER_DELIVERY'", payload['arrivalEventId'])
                if not delivery:
                    result = review(event_id, payload, 'supplier delivery missing')
                else:
                    supplier_event = json.loads(str(delivery[0][0])).get('supplierEventId')
                    supplier_rows = query("SELECT Payload FROM SC_Data.TDASimulationEvent WHERE ID=? AND EventType='SUPPLIER_ORDER'", supplier_event)
                    source = json.loads(str(supplier_rows[0][0])) if supplier_rows else {}
                    ref = source.get('reference', {})
                    lines = query('SELECT uid,productId,quantityShipped,unitOfMeasure FROM SC_Data.SupplyShipmentLine WHERE supplyShipmentId=?', payload['shipmentId'])
                    if len(lines) != 1 or not ref.get('associationId') or ref.get('unitPrice') is None or ref.get('unitWeightKg') is None or ref.get('currency') != 'USD':
                        result = review(event_id, payload, 'missing or ambiguous supplier reference')
                    else:
                        line_id, product, quantity, unit = lines[0]
                        amount = Decimal(str(quantity))
                        if not amount.is_finite() or amount <= 0 or amount != amount.to_integral_value() or amount > 100000 or str(unit).upper() != 'EACH':
                            result = review(event_id, payload, 'quantity must be 1 to 100000 whole EACH items')
                        elif query('SELECT ID FROM SC_Data.TDAGoodsReceipt WHERE ShipmentID=?', payload['shipmentId']):
                            result = review(event_id, payload, 'shipment already has a manual receipt')
                        elif not query('SELECT uid FROM SC_Data.ProductSupplier WHERE uid=? AND productId=? AND supplierId=?', ref['associationId'], product, source.get('request', {}).get('supplierId', '')):
                            result = review(event_id, payload, 'product-supplier association is unavailable')
                        else:
                            request = source['request']
                            if request.get('productId') != product or Decimal(str(request.get('quantity'))) != amount or str(request.get('unit', '')).upper() != 'EACH':
                                raise ValueError('Shipment does not match the ordered product and quantity')
                            price, unit_weight = Decimal(str(ref['unitPrice'])), Decimal(str(ref['unitWeightKg']))
                            if not price.is_finite() or price < 0 or not unit_weight.is_finite() or unit_weight <= 0:
                                raise ValueError('Invalid snapshotted supplier price or weight')
                            settings = json.loads(str(snapshot))['settings']
                            probability = Decimal(str(settings['INBOUND_DAMAGE_PROBABILITY']['value']))
                            if not probability.is_finite() or not 0 <= probability <= 1:
                                raise ValueError('Invalid inbound damage probability')
                            threshold = int(probability * Decimal(100000000))
                            damaged = sum(RANDOM.randrange(100000000) < threshold for _ in range(int(amount)))
                            rules = load('tda_warehouse_rules', 'TDA-WarehouseRules.py')
                            sampled = rules.sample_quantity(amount)
                            token = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-inbound-lot:' + str(event_id))
                            cells = query("SELECT ID,AreaID FROM SC_Data.TDAStorageCell WHERE AreaID IN ('A','B') ORDER BY ID")
                            sample_cells = query("SELECT ID FROM SC_Data.TDAStorageCell WHERE AreaID='SAMPLE' ORDER BY ID")
                            if not cells or not sample_cells:
                                raise ValueError('Storage or sample cells are missing')
                            cell = str(cells[token.int % len(cells)][0])
                            sample_cell = str(sample_cells[token.int % len(sample_cells)][0])
                            expiry = (datetime.fromisoformat(str(delivery[0][1])).date() + timedelta(days=30 + token.int % 91)).isoformat() + ' 00:00:00'
                            lot = 'SIM-' + token.hex
                            receipt_id = identifier('tda-auto-receipt:', event_id)
                            receipt_line = identifier('tda-auto-receipt-line:', event_id)
                            site_rows = query('SELECT destinationLocationId FROM SC_Data.SupplyShipment WHERE uid=? AND supplierId=?', payload['shipmentId'], request['supplierId'])
                            if not site_rows:
                                raise ValueError('Shipment supplier or destination is missing')
                            site = str(site_rows[0][0])
                            query('INSERT INTO SC_Data.TDAGoodsReceipt (ID,SupplierID,ShipmentID,ReceivedAt,OperatorID,StatusCode) VALUES (?,?,?,CURRENT_TIMESTAMP,?,?)', receipt_id, request['supplierId'], payload['shipmentId'], 'SIM', 'CHECKED')
                            query('INSERT INTO SC_Data.TDAGoodsReceiptLine (ID,ReceiptID,ProductID,LotNumber,ExpectedQuantity,CountedQuantity,AcceptedQuantity,RejectedQuantity,UoM,ConditionCode,ReasonCode,ShipmentLineID) VALUES (?,?,?,?,?,?,?,0,?,?,NULL,?)', receipt_line, receipt_id, product, lot, str(amount), str(amount), str(amount), 'EACH', 'DAMAGED' if damaged else 'GOOD', line_id)
                            sample_id = None
                            if sampled:
                                sample_id = identifier('tda-inbound-sample:', event_id)
                                inventory(sample_id, product, site, sample_cell, sampled, lot, expiry, stamp, ref)
                            stage = 'REPAIR' if damaged else 'PUTAWAY'
                            kind = 'RECEIVING_REPAIR' if damaged else 'PUTAWAY'
                            task_weight = Decimal(str(ref['unitWeightKg'])) * (damaged if damaged else amount)
                            next_task = add_task(run_id, event_id, kind, task_weight, stamp)
                            payload.update({'stage': stage, 'receiptId': receipt_id, 'receiptLineId': receipt_line, 'productId': str(product), 'quantity': str(amount),
                                            'damagedQuantity': damaged, 'sampleQuantity': sampled, 'sampleInventoryId': sample_id,
                                            'site': site, 'cell': cell, 'lot': lot, 'expiration': expiry, 'reference': ref,
                                            'receivingCompletedAt': stamp})
                            query('UPDATE SC_Data.TDASimulationEvent SET Payload=? WHERE ID=?', json.dumps(payload, separators=(',', ':')), event_id)
                            result = {'http_status': 200, 'processed': 1, 'stage': stage, 'eventId': event_id,
                                      'receiptId': receipt_id, 'damagedQuantity': damaged, 'sampleQuantity': sampled, 'nextTaskId': next_task}
            elif stage == 'REPAIR':
                query("UPDATE SC_Data.TDAGoodsReceiptLine SET ConditionCode='GOOD' WHERE ID=?", payload['receiptLineId'])
                next_task = add_task(run_id, event_id, 'PUTAWAY', Decimal(payload['quantity']) * Decimal(str(payload['reference']['unitWeightKg'])), stamp)
                payload['stage'], payload['repairCompletedAt'] = 'PUTAWAY', stamp
                query('UPDATE SC_Data.TDASimulationEvent SET Payload=? WHERE ID=?', json.dumps(payload, separators=(',', ':')), event_id)
                result = {'http_status': 200, 'processed': 1, 'stage': 'PUTAWAY', 'eventId': event_id, 'nextTaskId': next_task}
            else:
                previous = reservations.physical_snapshot()
                quantity = Decimal(payload['quantity'])
                sample = int(payload['sampleQuantity'])
                remainder = quantity - sample
                new_ids = []
                if remainder:
                    uid = identifier('tda-inbound-stock:', event_id)
                    inventory(uid, payload['productId'], payload['site'], payload['cell'], remainder, payload['lot'], payload['expiration'], stamp, payload['reference'])
                    new_ids.append(uid)
                if sample:
                    uid = payload['sampleInventoryId']
                    sample_row = query("SELECT i.quantity,i.productId,i.lotNumber FROM SC_Data.ProductInventory i JOIN SC_Data.TDAStorageCell c ON c.ID=i.locationNumber WHERE i.uid=? AND c.AreaID='SAMPLE'", uid)
                    if not sample_row or Decimal(str(sample_row[0][0])) != sample or sample_row[0][1] != payload['productId'] or sample_row[0][2] != payload['lot']:
                        raise ValueError('Sample stock is missing or changed')
                    query('UPDATE SC_Data.ProductInventory SET locationNumber=?,storageDate=CAST(? AS TIMESTAMP) WHERE uid=?', payload['cell'], stamp, uid)
                    new_ids.append(uid)
                storage = load('tda_storage', 'TDA-StorageCosts.py')
                rate = storage.rate_from_snapshot(snapshot)
                for uid in new_ids:
                    stored_quantity = query('SELECT quantity FROM SC_Data.ProductInventory WHERE uid=?', uid)[0][0]
                    storage.open_segment(run_id, uid, stored_quantity, payload['reference']['unitWeightKg'], rate, stamp)
                if datetime.fromisoformat(payload['expiration']).date() < simulated_now.date():
                    for uid in new_ids:
                        env.set_block(uid, payload['productId'], 'EXPIRATION', True, 'EXPIRED', stamp)
                query("UPDATE SC_Data.TDAGoodsReceipt SET StatusCode='COMPLETE' WHERE ID=?", payload['receiptId'])
                payload.update({'stage': 'COMPLETE', 'putawayCompletedAt': stamp, 'stockInventoryIds': new_ids})
                query("UPDATE SC_Data.TDASimulationEvent SET Status='COMPLETED',Payload=? WHERE ID=?", json.dumps(payload, separators=(',', ':')), event_id)
                reservations.reconcile(previous)
                result = {'http_status': 200, 'processed': 1, 'stage': 'COMPLETE', 'eventId': event_id,
                          'stockInventoryIds': new_ids, 'quantityPlaced': str(quantity)}
            iris.sql.exec('COMMIT')
            return result
        iris.sql.exec('COMMIT')
        return {'http_status': 200, 'processed': 0}
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise
