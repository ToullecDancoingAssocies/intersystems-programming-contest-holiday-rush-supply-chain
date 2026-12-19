"""Hand ready packages to an arrived SIM carrier exactly once."""
from datetime import datetime, time as day_time, timedelta
from decimal import Decimal, ROUND_HALF_UP
import importlib.util
import json
import time
import uuid
import iris


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


def uid(prefix, value):
    return uuid.uuid5(uuid.NAMESPACE_URL, prefix + str(value)).hex


def staff_at(run_id, at):
    employees = query('SELECT ID,TeamCode FROM SC_Data.TDAEmployee WHERE RunID=?', run_id)
    if not employees:
        raise ValueError('Game workforce is missing')
    if at.weekday() >= 5:
        return False, []
    missing, present = [], False
    for employee, team in employees:
        shift = query('SELECT PlannedHours FROM SC_Data.TDAEmployeeShift WHERE RunID=? AND EmployeeID=? AND WorkDate=CAST(? AS DATE)', run_id, employee, at.date().isoformat())
        hours = Decimal(str(shift[0][0])) if shift else Decimal(8)
        if hours < 8 or hours > 10 or hours * 2 != (hours * 2).to_integral_value():
            raise ValueError('Invalid employee shift')
        begin = datetime.combine(at.date(), day_time(6 if int(team) == 1 else 14))
        if not begin <= at < begin + timedelta(hours=float(hours)):
            continue
        attendance = query('SELECT Status,CAST(StartedAt AS VARCHAR(40)) FROM SC_Data.TDAAttendance WHERE RunID=? AND EmployeeID=? AND WorkDate=CAST(? AS DATE)', run_id, employee, at.date().isoformat())
        if not attendance:
            missing.append(str(employee))
        elif attendance[0][0] == 'PRESENT' and datetime.fromisoformat(str(attendance[0][1])) <= at:
            present = True
        elif attendance[0][0] not in ('PRESENT', 'ABSENT'):
            raise ValueError('Invalid attendance status')
    return present, missing


def valid_contents(run_id, package, order, sales_line, sold_quantity, at, blocked, held):
    all_lines = query('SELECT uid,lineNumber,productId,quantity,unitOfMeasure,value,valueCurrency FROM SC_Data.SalesOrderLine WHERE salesOrderId=? ORDER BY lineNumber,uid', order)
    contents = query('SELECT SalesOrderLineID,InventoryID,ProductID,Quantity FROM SC_Data.TDAOrderPackageItem WHERE PackageID=?', package)
    if not all_lines or not contents:
        return None
    lines = []
    for line, number, product, quantity, unit, line_value, line_currency in all_lines:
        if sales_line not in (None, '') and str(line) != str(sales_line):
            continue
        shipped = query("SELECT sl.quantityShipped,sl.value,sl.valueCurrency FROM SC_Data.SalesShipmentLine sl JOIN SC_Data.SalesShipment s ON s.uid=sl.salesShipmentId WHERE sl.salesOrderLineId=? AND UPPER(s.status) IN ('SHIPPED','DELIVERED')", line)
        sent = sum((Decimal(str(row[0])) for row in shipped), Decimal(0))
        remaining = Decimal(str(quantity)) - sent
        selected = remaining if sales_line in (None, '') else Decimal(str(sold_quantity))
        if selected <= 0 or selected > remaining or (sales_line in (None, '') and sent > 0):
            return None
        shipment_value = None
        if line_value not in (None, '') and line_currency == 'USD' and all(row[1] not in (None, '') and row[2] == line_currency for row in shipped):
            total_value = Decimal(str(line_value))
            previous_value = sum((Decimal(str(row[1])) for row in shipped), Decimal(0))
            if selected == remaining:
                shipment_value = total_value - previous_value
            else:
                shipment_value = (total_value * selected / Decimal(str(quantity))).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
            if not shipment_value.is_finite() or shipment_value < 0 or shipment_value >= Decimal('10000000000000'):
                shipment_value = None
        lines.append((line, number, product, selected, unit, shipment_value, line_currency if shipment_value is not None else None))
    if not lines or (sales_line not in (None, '') and len(lines) != 1):
        return None
    required, actual, by_stock = {}, {}, {}
    for line, _, _, quantity, unit, _, _ in lines:
        if str(unit).upper() != 'EACH':
            return None
        snapshot = query("SELECT Payload FROM SC_Data.TDASimulationEvent WHERE ID=? AND RunID=? AND EventType='ORDER_COMPONENTS' AND Status='SNAPSHOT'", uid('tda-order-components:', line), run_id)
        if not snapshot:
            return None
        frozen = json.loads(str(snapshot[0][0]))
        if frozen.get('lineId') != line or frozen.get('orderId') != order:
            return None
        for item in frozen['componentsPerUnit']:
            if item.get('unit') != 'EACH':
                return None
            key = (str(line), str(item['productId']))
            required[key] = required.get(key, Decimal(0)) + Decimal(str(quantity)) * Decimal(str(item['quantity']))
    for line, stock, product, amount in contents:
        amount = Decimal(str(amount))
        if not amount.is_finite() or amount <= 0:
            return None
        key = (str(line), str(product))
        actual[key] = actual.get(key, Decimal(0)) + amount
        by_stock[str(stock)] = by_stock.get(str(stock), Decimal(0)) + amount
        rows = query('SELECT s.productId,s.quantity,CAST(s.expirationDate AS VARCHAR(32)),s.status,c.AreaID FROM SC_Data.ProductInventory s LEFT JOIN SC_Data.TDAStorageCell c ON c.ID=s.locationNumber WHERE s.uid=?', stock)
        if not rows:
            return None
        actual_product, qty, expiry, status, area = rows[0]
        if actual_product != product or str(stock) in blocked or qty in (None, '') or Decimal(str(qty)) < held.get(str(stock), Decimal(0)) or not expiry or datetime.fromisoformat(str(expiry)).date() < at.date() or status not in (None, '') or area not in ('A','B'):
            return None
    return (lines, by_stock) if required == actual else None


def process(run_id):
    iris.sql.exec('START TRANSACTION')
    try:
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
        events = query("SELECT ID,Payload FROM SC_Data.TDASimulationEvent WHERE RunID=? AND EventType='CARRIER_VISIT' AND Status='ARRIVED' ORDER BY ScheduledAt,ID", run_id)
        for event_id, raw in events:
            visit = json.loads(str(raw))
            if visit.get('handoverProcessed'):
                continue
            at = datetime.fromisoformat(visit['actualArrival'])
            simulated_start = datetime.fromtimestamp(start)
            simulated_now = simulated_start + timedelta(hours=(now-start)/speed)
            if at.tzinfo is not None or not simulated_start.replace(microsecond=0) <= at <= simulated_now:
                raise ValueError('Carrier arrival is outside the current game time')
            clock = query("SELECT CAST(ScheduledAt AS VARCHAR(40)) FROM SC_Data.TDASimulationEvent WHERE ID=? AND RunID=? AND EventType='WORK_CLOCK'", uid('tda-work-clock:', run_id), run_id)
            if not clock or datetime.fromisoformat(str(clock[0][0])) < at:
                iris.sql.exec('COMMIT')
                return {'http_status': 200, 'processed': 0, 'waitingForWorkClock': True}
            present, missing = staff_at(run_id, at)
            if not present and missing:
                iris.sql.exec('COMMIT')
                return {'http_status': 200, 'processed': 0, 'waitingForAttendance': missing}
            capacity = Decimal(str(visit['capacityKg']))
            if not capacity.is_finite() or capacity <= 0 or visit.get('visitType') not in ('STANDARD', 'OVERSIZED'):
                raise ValueError('Unsupported carrier capacity or visit type')
            if visit.get('visitType') == 'OVERSIZED' and not visit.get('oversizedPackageId'):
                raise ValueError('Oversized visit has no designated package')
            query("UPDATE SC_Data.TDAReservationControl SET Revision=Revision+1 WHERE ID='GLOBAL'")
            spec = importlib.util.spec_from_file_location('tda_reservations', '/opt/tda-python/TDA-Reservations.py')
            reservations = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(reservations)
            previous = reservations.physical_snapshot()
            blocked = {str(row[0]) for row in query('SELECT InventoryID FROM SC_Data.TDAInventoryBlock WHERE Active=1')}
            held = {}
            for stock, quantity in query("SELECT i.InventoryID,i.Quantity FROM SC_Data.TDAOrderPackageItem i JOIN SC_Data.TDAOrderPackage p ON p.ID=i.PackageID WHERE p.Status IN ('PREPARING','READY')"):
                held[str(stock)] = held.get(str(stock), Decimal(0)) + Decimal(str(quantity))
            packages = query("SELECT p.ID,p.OrderID,p.SalesOrderLineID,p.SoldQuantity,p.WeightKg,o.customerId,o.shipToLocationId FROM SC_Data.TDAOrderPackage p JOIN SC_Data.SalesOrder o ON o.uid=p.OrderID WHERE p.RunID=? AND p.Status='READY' AND p.ReadyAt<=CAST(? AS TIMESTAMP) AND UPPER(o.orderStatus) IN ('OPEN','PARTIALSHIP') ORDER BY o.orderPlacedDate,p.ID", run_id, at.strftime('%Y-%m-%d %H:%M:%S.%f')) if present else []
            collected, remaining = [], capacity
            for package, order, sales_line, sold_quantity, weight, customer, destination in packages:
                if visit['visitType'] == 'OVERSIZED' and package != visit['oversizedPackageId']:
                    continue
                weight = Decimal(str(weight))
                if not weight.is_finite() or weight <= 0:
                    raise ValueError('Invalid package weight')
                if weight > remaining:
                    continue
                valid = valid_contents(run_id, package, order, sales_line, sold_quantity, at, blocked, held)
                if valid is None:
                    continue
                lines, stock_quantities = valid
                shipment = uid('tda-sales-shipment:', package)
                if query('SELECT uid FROM SC_Data.SalesShipment WHERE uid=?', shipment):
                    raise ValueError('Shipment already exists without a completed package')
                query('INSERT INTO SC_Data.SalesShipment (uid,carrierId,customerId,originLocationId,destinationLocationId,status,weight,weightUom,actualShipDate,deliveredDateTime) VALUES (?,?,?,?,?,?,?,?,CAST(? AS TIMESTAMP),CAST(? AS TIMESTAMP))', shipment, visit['carrierId'], customer, 'LOC-WARE-001', destination, 'Delivered', str(weight), 'KG', visit['actualArrival'], visit['actualArrival'])
                for index, (line, number, product, quantity, unit, value, currency) in enumerate(lines, 1):
                    if value is None:
                        query('INSERT INTO SC_Data.SalesShipmentLine (uid,salesShipmentId,lineNumber,salesOrderId,salesOrderLineId,salesOrderLineNumber,productId,quantityShipped,unitOfMeasure,value,valueCurrency) VALUES (?,?,?,?,?,?,?,?,?,NULL,NULL)', shipment + '-' + str(index), shipment, str(index), order, line, number, product, str(quantity), unit)
                    else:
                        query('INSERT INTO SC_Data.SalesShipmentLine (uid,salesShipmentId,lineNumber,salesOrderId,salesOrderLineId,salesOrderLineNumber,productId,quantityShipped,unitOfMeasure,value,valueCurrency) VALUES (?,?,?,?,?,?,?,?,?,?,?)', shipment + '-' + str(index), shipment, str(index), order, line, number, product, str(quantity), unit, str(value), currency)
                for stock, amount in stock_quantities.items():
                    query('UPDATE SC_Data.ProductInventory SET quantity=quantity-? WHERE uid=?', str(amount), stock)
                    held[stock] -= amount
                all_lines = query('SELECT uid,quantity FROM SC_Data.SalesOrderLine WHERE salesOrderId=?', order)
                complete = True
                for line_id, ordered in all_lines:
                    shipped = query("SELECT sl.quantityShipped FROM SC_Data.SalesShipmentLine sl JOIN SC_Data.SalesShipment s ON s.uid=sl.salesShipmentId WHERE sl.salesOrderLineId=? AND UPPER(s.status) IN ('SHIPPED','DELIVERED')", line_id)
                    sent = sum((Decimal(str(row[0])) for row in shipped), Decimal(0))
                    if sent > Decimal(str(ordered)):
                        raise ValueError('Shipment exceeds ordered quantity')
                    if sent < Decimal(str(ordered)):
                        complete = False
                query('UPDATE SC_Data.SalesOrder SET orderStatus=? WHERE uid=?', 'Delivered' if complete else 'PartialShip', order)
                if complete:
                    pickup_epoch = start + (at-datetime.fromtimestamp(start)).total_seconds() / 3600 * speed
                    query("UPDATE SC_Data.TDAGameOrder SET PickupEpoch=?,PickupBy='SIM-CARRIER' WHERE ID=? AND RunID=?", str(pickup_epoch), order, run_id)
                else:
                    query('UPDATE SC_Data.TDAGameOrder SET PickupEpoch=NULL,PickupBy=NULL WHERE ID=? AND RunID=?', order, run_id)
                query("UPDATE SC_Data.TDAOrderPackage SET Status='SHIPPED',PickedUpAt=CAST(? AS TIMESTAMP),ShipmentID=? WHERE ID=?", visit['actualArrival'], shipment, package)
                collected.append({'packageId': str(package), 'orderId': str(order), 'shipmentId': shipment, 'weightKg': str(weight), 'orderComplete': complete})
                remaining -= weight
            if collected:
                reservations.reconcile(previous)
            visit.update({'handoverProcessed': True, 'staffPresent': present, 'collectedPackages': collected, 'unusedCapacityKg': str(remaining)})
            query('UPDATE SC_Data.TDASimulationEvent SET Payload=? WHERE ID=?', json.dumps(visit, separators=(',', ':')), event_id)
            iris.sql.exec('COMMIT')
            return {'http_status': 200, 'processed': 1, 'visitEventId': str(event_id), 'staffPresent': present,
                    'collectedPackages': collected, 'unusedCapacityKg': str(remaining)}
        iris.sql.exec('COMMIT')
        return {'http_status': 200, 'processed': 0}
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise
