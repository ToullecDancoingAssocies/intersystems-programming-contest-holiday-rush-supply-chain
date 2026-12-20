"""Automatically request SIM carrier visits for forecast package weight."""
from datetime import datetime, timedelta
from decimal import Decimal
import json
import time
import uuid
import iris


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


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
        if not snapshot:
            iris.sql.exec('ROLLBACK')
            return {'http_status': 409, 'error': 'Game has no settings snapshot'}
        settings = json.loads(str(snapshot))['settings']
        threshold = Decimal(str(settings['PICKUP_TRIGGER_KG']['value']))
        capacity = Decimal(str(settings['PICKUP_CAPACITY_KG']['value']))
        standard_cost = Decimal(str(settings['PICKUP_COST']['value']))
        oversized_cost = Decimal(str(settings['OVERSIZED_PICKUP_COST']['value']))
        if any(not x.is_finite() for x in (threshold, capacity, standard_cost, oversized_cost)) or threshold <= 0 or capacity <= 0 or standard_cost < 0 or oversized_cost < 0:
            raise ValueError('Invalid carrier configuration')
        packages = query("SELECT ID,WeightKg FROM SC_Data.TDAOrderPackage WHERE RunID=? AND Status IN ('PREPARING','READY') ORDER BY CreatedAt,ID", run_id)
        simulated_now = datetime.fromtimestamp(start) + timedelta(hours=(now-start)/speed)
        unusable = {str(row[0]) for row in query("SELECT i.PackageID FROM SC_Data.TDAOrderPackageItem i JOIN SC_Data.TDAOrderPackage p ON p.ID=i.PackageID LEFT JOIN SC_Data.ProductInventory s ON s.uid=i.InventoryID LEFT JOIN SC_Data.TDAStorageCell c ON c.ID=s.locationNumber LEFT JOIN SC_Data.TDAInventoryBlock b ON b.InventoryID=i.InventoryID AND b.Active=1 WHERE p.RunID=? AND p.Status IN ('PREPARING','READY') AND (s.uid IS NULL OR b.ID IS NOT NULL OR s.expirationDate IS NULL OR s.expirationDate<CAST(? AS DATE) OR c.AreaID IS NULL OR c.AreaID NOT IN ('A','B') OR (s.status IS NOT NULL AND s.status<>''))", run_id, simulated_now.date().isoformat())}
        packages = [row for row in packages if str(row[0]) not in unusable]
        if not packages:
            iris.sql.exec('COMMIT')
            return {'http_status': 200, 'processed': 0}
        if any(not Decimal(str(weight)).is_finite() or Decimal(str(weight)) <= 0 for _, weight in packages):
            raise ValueError('Invalid package weight')
        requests = query("SELECT ID,Status,Payload FROM SC_Data.TDASimulationEvent WHERE RunID=? AND EventType='CARRIER_REQUEST' AND Status IN ('PENDING','DISPATCHING','COMPLETED')", run_id)
        visits_by_id = {str(uid): (status, raw) for uid, status, raw in query("SELECT ID,Status,Payload FROM SC_Data.TDASimulationEvent WHERE RunID=? AND EventType='CARRIER_VISIT'", run_id)}
        standard_pending, oversized_pending = 0, set()
        for event_id, status, raw in requests:
            payload = json.loads(str(raw))
            active = status in ('PENDING', 'DISPATCHING')
            if status == 'COMPLETED':
                visit_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-carrier-visit:' + str(event_id)).hex
                visit_row = visits_by_id.get(visit_id)
                if not visit_row:
                    iris.sql.exec('ROLLBACK')
                    return {'http_status': 409, 'error': 'A dispatched carrier request has no visit; recovery required'}
                visit_status, visit_raw = visit_row
                visit = json.loads(str(visit_raw))
                active = visit_status == 'PENDING' or (visit_status == 'ARRIVED' and not visit.get('handoverProcessed'))
            if active:
                if payload['request']['visitType'] == 'STANDARD':
                    standard_pending += 1
                elif payload['request']['visitType'] == 'OVERSIZED':
                    oversized_pending.add(payload.get('oversizedPackageId'))
        oversized = [(str(package), Decimal(str(weight))) for package, weight in packages if Decimal(str(weight)) > capacity and str(package) not in oversized_pending]
        ordinary = sum((Decimal(str(weight)) for _, weight in packages if Decimal(str(weight)) <= capacity), Decimal(0))
        if oversized:
            package_id, package_weight = oversized[0]
            visit_type, visit_capacity, cost = 'OVERSIZED', package_weight, oversized_cost
        elif ordinary - Decimal(standard_pending) * capacity >= threshold:
            package_id = None
            visit_type, visit_capacity, cost = 'STANDARD', capacity, standard_cost
        else:
            iris.sql.exec('COMMIT')
            return {'http_status': 200, 'processed': 0}
        config_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-auto-carrier:' + run_id).hex
        config = query("SELECT Payload FROM SC_Data.TDASimulationEvent WHERE ID=? AND RunID=? AND EventType='AUTO_CARRIER_CONFIG'", config_id, run_id)
        if config:
            carrier = json.loads(str(config[0][0]))['carrierId']
            if not query('SELECT uid FROM SC_Data.Carrier WHERE uid=?', carrier):
                raise ValueError('The game default carrier no longer exists')
        else:
            carriers = query("SELECT uid FROM SC_Data.Carrier WHERE UPPER(status)='ACTIVE' ORDER BY uid")
            if not carriers:
                iris.sql.exec('ROLLBACK')
                return {'http_status': 409, 'error': 'No active carrier is available'}
            names = [str(row[0]) for row in carriers]
            carrier = 'CAR001' if 'CAR001' in names else names[0]
            stamp = (datetime.fromtimestamp(start) + timedelta(hours=(now-start)/speed)).strftime('%Y-%m-%d %H:%M:%S')
            query('INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES (?,?,?,CAST(? AS TIMESTAMP),?,?)', config_id, run_id, 'AUTO_CARRIER_CONFIG', stamp, 'SNAPSHOT', json.dumps({'carrierId': carrier}, separators=(',', ':')))
        requested_at = (datetime.fromtimestamp(start) + timedelta(hours=(now-start)/speed)).strftime('%Y-%m-%d %H:%M:%S')
        request_id = 'auto-' + uuid.uuid4().hex
        event_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-carrier-request:' + run_id + ':' + request_id).hex
        request = {'requestId': request_id, 'carrierId': carrier, 'trigger': 'AUTOMATIC', 'visitType': visit_type}
        sim_request = {'requestId': event_id, 'runId': run_id, 'carrierId': carrier, 'trigger': 'AUTOMATIC', 'visitType': visit_type, 'requestedAt': requested_at}
        payload = {'request': request, 'simRequest': sim_request, 'capacityKg': str(visit_capacity), 'visitCost': str(cost), 'currency': 'USD', 'oversizedPackageId': package_id}
        query('INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES (?,?,?,CAST(? AS TIMESTAMP),?,?)', event_id, run_id, 'CARRIER_REQUEST', requested_at, 'PENDING', json.dumps(payload, separators=(',', ':')))
        iris.sql.exec('COMMIT')
        return {'http_status': 200, 'processed': 1, 'eventId': event_id, 'visitType': visit_type,
                'carrierId': carrier, 'oversizedPackageId': package_id, 'forecastStandardKg': str(ordinary)}
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise
