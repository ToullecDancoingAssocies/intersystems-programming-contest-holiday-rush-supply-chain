"""Advance recorded warehouse work using simulated attendance and team priorities."""
from datetime import datetime, time as day_time, timedelta
from decimal import Decimal, ROUND_DOWN, ROUND_HALF_UP
import json
import time
import uuid
import iris

FINE = Decimal('0.000000001')
COARSE = Decimal('0.001')


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


def stamp(value):
    return value.strftime('%Y-%m-%d %H:%M:%S.%f')


def parse(value):
    return datetime.fromisoformat(str(value))


def advance_locked(run_id, target):
    """Advance under the caller's transaction and run lock; never changes stock."""
    runs = query('SELECT SettingsSnapshot FROM SC_Data.TDAGameRun WHERE ID=?', run_id)
    if not runs or not runs[0][0]:
        return {'http_status': 409, 'error': 'Game has no settings snapshot'}
    settings = json.loads(str(runs[0][0]))['settings']
    rate = Decimal(str(settings['PRODUCTIVITY_KG_PER_HOUR']['value']))
    if not rate.is_finite() or rate <= 0:
        raise ValueError('Productivity must be positive')
    clock_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-work-clock:' + run_id).hex
    clocks = query("SELECT CAST(ScheduledAt AS VARCHAR(40)) FROM SC_Data.TDASimulationEvent WHERE ID=? AND RunID=? AND EventType='WORK_CLOCK'", clock_id, run_id)
    if not clocks:
        return {'http_status': 409, 'error': 'Game has no work clock'}
    cursor = parse(clocks[0][0])
    if target < cursor:
        return {'http_status': 409, 'error': 'Simulated work clock cannot move backwards'}
    employees = {str(uid): {'team': int(team)} for uid, team in query('SELECT ID,TeamCode FROM SC_Data.TDAEmployee WHERE RunID=?', run_id)}
    priorities = {int(team): str(priority) for team, priority in query('SELECT TeamCode,Priority FROM SC_Data.TDATeamPriority WHERE RunID=?', run_id)}
    if not employees or set(priorities) != {1, 2}:
        return {'http_status': 409, 'error': 'Game workforce or team priority is missing'}
    attendance = {(str(employee), str(day)[:10]): (str(status), parse(started))
                  for employee, day, status, started in query('SELECT EmployeeID,CAST(WorkDate AS VARCHAR(16)),Status,CAST(StartedAt AS VARCHAR(40)) FROM SC_Data.TDAAttendance WHERE RunID=?', run_id)}
    shifts = {(str(employee), str(day)[:10]): Decimal(str(hours))
              for employee, day, hours in query('SELECT EmployeeID,CAST(WorkDate AS VARCHAR(16)),PlannedHours FROM SC_Data.TDAEmployeeShift WHERE RunID=?', run_id)}
    held = {}
    for stock, quantity in query("SELECT i.InventoryID,i.Quantity FROM SC_Data.TDAOrderPackageItem i JOIN SC_Data.TDAOrderPackage p ON p.ID=i.PackageID WHERE p.Status IN ('PREPARING','READY')"):
        held[str(stock)] = held.get(str(stock), Decimal(0)) + Decimal(str(quantity))
    blocked_lots = {str(row[0]) for row in query('SELECT InventoryID FROM SC_Data.TDAInventoryBlock WHERE Active=1')}
    tasks = {}
    for uid, kind, source, weight, fine, coarse, status, created in query("SELECT ID,TaskType,SourceID,WeightKg,ProgressFine,CompletedKg,Status,CAST(CreatedAt AS VARCHAR(40)) FROM SC_Data.TDAWarehouseTask WHERE RunID=? AND Status IN ('WAITING','ACTIVE') ORDER BY CreatedAt,ID", run_id):
        if kind not in ('RECEIVING', 'RECEIVING_REPAIR', 'PUTAWAY', 'ENV_INSPECTION', 'ENV_REPAIR', 'PREPARATION'):
            continue
        package_lots = []
        if kind == 'PREPARATION':
            packages = query("SELECT ID FROM SC_Data.TDAOrderPackage WHERE RunID=? AND (ID=? OR (SalesOrderLineID IS NULL AND OrderID=?)) AND Status='PREPARING'", run_id, source, source)
            if not packages:
                continue  # A technical request has no physical allocation yet.
            package_lots = query('SELECT i.InventoryID,CAST(s.expirationDate AS VARCHAR(32)),s.quantity,s.status,c.AreaID FROM SC_Data.TDAOrderPackageItem i LEFT JOIN SC_Data.ProductInventory s ON s.uid=i.InventoryID LEFT JOIN SC_Data.TDAStorageCell c ON c.ID=s.locationNumber WHERE i.PackageID=?', packages[0][0])
            if not package_lots:
                raise ValueError('Preparation package has no physical contents')
        else:
            source_type = 'ENVIRONMENT_INSPECTION' if kind in ('ENV_INSPECTION', 'ENV_REPAIR') else 'RECEIVING_WAIT'
            if not query('SELECT ID FROM SC_Data.TDASimulationEvent WHERE ID=? AND RunID=? AND EventType=? AND Status=?', source, run_id, source_type, 'PENDING'):
                raise ValueError('Work task source is no longer pending')
        eligible_lots = all(str(stock) not in blocked_lots and expiry and qty not in (None, '') and Decimal(str(qty)) >= held.get(str(stock), Decimal(0)) and status in (None, '') and area in ('A','B') for stock, expiry, qty, status, area in package_lots)
        expirations = [parse(expiry).date() for _, expiry, _, _, _ in package_lots if expiry]
        tasks[str(uid)] = {'id': str(uid), 'type': kind, 'weight': Decimal(str(weight)),
                           'done': Decimal(str(fine if fine not in (None, '') else coarse)),
                           'status': str(status), 'created': parse(created), 'completed': None,
                           'eligibleLots': eligible_lots, 'expirations': expirations}
    work = {}
    for uid, task, employee, day, started, completed in query('SELECT ID,TaskID,EmployeeID,CAST(WorkDate AS VARCHAR(16)),CAST(StartedAt AS VARCHAR(40)),CompletedKg FROM SC_Data.TDATaskWork WHERE RunID=? AND EndedAt IS NULL', run_id):
        employee, task = str(employee), str(task)
        if employee in work or employee not in employees or task not in tasks:
            raise ValueError('Invalid or overlapping active employee assignment')
        work[employee] = {'id': str(uid), 'task': task, 'employee': employee, 'day': str(day)[:10],
                          'started': parse(started), 'ended': None, 'done': Decimal(str(completed)), 'new': False}
    all_work = list(work.values())
    finished = []
    blocked = []

    def available(at):
        result, unknown = {}, []
        if at.weekday() >= 5:
            return result, unknown
        day = at.date().isoformat()
        for employee, info in sorted(employees.items()):
            team = info['team']
            start = datetime.combine(at.date(), day_time(6 if team == 1 else 14))
            hours = shifts.get((employee, day), Decimal(8))
            end = start + timedelta(hours=float(hours))
            if not start <= at < end:
                continue
            observed = attendance.get((employee, day))
            if observed is None:
                unknown.append(employee)
            elif observed[0] == 'PRESENT' and observed[1] <= at:
                result[employee] = (team, day, end)
        return result, unknown

    def next_shift_boundary(at):
        boundaries = []
        for offset in range(8):
            day = at.date() + timedelta(days=offset)
            if day.weekday() >= 5:
                continue
            for employee, info in employees.items():
                begin = datetime.combine(day, day_time(6 if info['team'] == 1 else 14))
                end = begin + timedelta(hours=float(shifts.get((employee, day.isoformat()), Decimal(8))))
                boundaries.extend(value for value in (begin, end) if value > at)
        return min(boundaries) if boundaries else target

    def close(employee, when):
        work.pop(employee)['ended'] = when

    iterations = 0
    while cursor < target:
        iterations += 1
        if iterations > 10000:
            raise ValueError('Work scheduling exceeded the safe iteration limit')
        def eligible(task):
            return task['eligibleLots'] and all(day >= cursor.date() for day in task['expirations'])
        ready = [task for task in tasks.values() if task['status'] != 'WORK_DONE' and task['created'] <= cursor and eligible(task)]
        if not ready and not work:
            future = [task['created'] for task in tasks.values() if task['status'] != 'WORK_DONE' and task['created'] > cursor]
            cursor = min([target] + future)
            continue
        present, unknown = available(cursor)
        if unknown:
            blocked = unknown
            break
        for employee in list(work):
            if employee not in present or not eligible(tasks[work[employee]['task']]):
                close(employee, cursor)
        for task in ready:
            if task['done'] >= task['weight']:
                task['done'], task['status'], task['completed'] = task['weight'], 'WORK_DONE', cursor
                for employee in [eid for eid, assignment in work.items() if assignment['task'] == task['id']]:
                    close(employee, cursor)
                finished.append(task['id'])
        ready = [task for task in ready if task['status'] != 'WORK_DONE']
        for employee, (team, workday, _) in sorted(present.items()):
            if employee in work or not ready:
                continue
            def rank(task):
                urgent = task['type'] in ('ENV_INSPECTION', 'ENV_REPAIR')
                preferred = ((task['type'] in ('RECEIVING', 'RECEIVING_REPAIR', 'PUTAWAY') and priorities[team] == 'RECEPTION') or (task['type'] == 'PREPARATION' and priorities[team] == 'PREPARATION'))
                return (0 if urgent else 1 if preferred else 2, task['created'], task['id'])
            task = min(ready, key=rank)
            item = {'id': uuid.uuid4().hex, 'task': task['id'], 'employee': employee, 'day': workday,
                    'started': cursor, 'ended': None, 'done': Decimal(0), 'new': True}
            work[employee] = item
            all_work.append(item)
        for task in tasks.values():
            if task['status'] != 'WORK_DONE':
                task['status'] = 'ACTIVE' if any(item['task'] == task['id'] for item in work.values()) else 'WAITING'
        boundary = min(target, next_shift_boundary(cursor))
        future = [task['created'] for task in tasks.values() if task['status'] != 'WORK_DONE' and task['created'] > cursor]
        if future:
            boundary = min(boundary, min(future))
        for task in ready:
            for expiry in task['expirations']:
                stop = datetime.combine(expiry + timedelta(days=1), day_time.min)
                if stop > cursor:
                    boundary = min(boundary, stop)
            count = sum(item['task'] == task['id'] for item in work.values())
            if count:
                seconds = (task['weight'] - task['done']) * Decimal(3600) / (rate * count)
                finish = cursor + timedelta(seconds=max(.000001, float(seconds)))
                boundary = min(boundary, finish)
        seconds = Decimal(str((boundary - cursor).total_seconds()))
        if seconds <= 0:
            raise ValueError('Work scheduler could not advance its clock')
        for task in ready:
            assigned = sorted((item for item in work.values() if item['task'] == task['id']), key=lambda item: item['employee'])
            if not assigned:
                continue
            delta = min(task['weight'] - task['done'], rate * seconds * len(assigned) / Decimal(3600)).quantize(FINE, rounding=ROUND_DOWN)
            share = (delta / len(assigned)).quantize(FINE, rounding=ROUND_DOWN)
            for index, item in enumerate(assigned):
                item['done'] += share if index < len(assigned)-1 else delta - share * (len(assigned)-1)
            task['done'] += delta
        cursor = boundary
    # Process exact completions at the boundary, even when it equals the target.
    for task in tasks.values():
        if task['status'] != 'WORK_DONE' and task['done'] >= task['weight']:
            task['done'], task['status'], task['completed'] = task['weight'], 'WORK_DONE', cursor
            for employee in [eid for eid, assignment in work.items() if assignment['task'] == task['id']]:
                close(employee, cursor)
            finished.append(task['id'])
    for task in tasks.values():
        coarse = task['done'].quantize(COARSE, rounding=ROUND_DOWN if task['status'] != 'WORK_DONE' else ROUND_HALF_UP)
        if task['completed'] is None:
            query('UPDATE SC_Data.TDAWarehouseTask SET ProgressFine=?,CompletedKg=?,Status=? WHERE ID=?', str(task['done']), str(coarse), task['status'], task['id'])
        else:
            query('UPDATE SC_Data.TDAWarehouseTask SET ProgressFine=?,CompletedKg=?,Status=?,CompletedAt=CAST(? AS TIMESTAMP) WHERE ID=?', str(task['done']), str(coarse), task['status'], stamp(task['completed']), task['id'])
    for item in all_work:
        if item['new']:
            end_expr = 'CAST(? AS TIMESTAMP)' if item['ended'] else 'NULL'
            values = [item['id'], run_id, item['task'], item['employee'], item['day'], stamp(item['started'])]
            if item['ended']:
                values.append(stamp(item['ended']))
            values.append(str(item['done']))
            query('INSERT INTO SC_Data.TDATaskWork (ID,RunID,TaskID,EmployeeID,WorkDate,StartedAt,EndedAt,CompletedKg) VALUES (?,?,?,?,CAST(? AS DATE),CAST(? AS TIMESTAMP),' + end_expr + ',?)', *values)
        elif item['ended']:
            query('UPDATE SC_Data.TDATaskWork SET EndedAt=CAST(? AS TIMESTAMP),CompletedKg=? WHERE ID=?', stamp(item['ended']), str(item['done']), item['id'])
        else:
            query('UPDATE SC_Data.TDATaskWork SET CompletedKg=? WHERE ID=?', str(item['done']), item['id'])
    query('UPDATE SC_Data.TDASimulationEvent SET ScheduledAt=CAST(? AS TIMESTAMP) WHERE ID=?', stamp(cursor), clock_id)
    return {'http_status': 200, 'processedThrough': stamp(cursor), 'completedTasks': finished,
            'needsAttendance': blocked, 'workIsPhysicalCompletion': False}


def tick(run_id):
    iris.sql.exec('START TRANSACTION')
    try:
        query('UPDATE SC_Data.TDAGameRun SET GameID=GameID WHERE ID=?', run_id)
        rows = query('SELECT StartedEpoch,DurationSeconds,HourSeconds FROM SC_Data.TDAGameRun WHERE ID=?', run_id)
        if not rows:
            iris.sql.exec('ROLLBACK')
            return {'http_status': 404, 'error': 'Game run not found'}
        start, duration, speed = map(float, rows[0])
        now = time.time()
        if now < start:
            iris.sql.exec('ROLLBACK')
            return {'http_status': 409, 'error': 'Game has not started'}
        target = datetime.fromtimestamp(start) + timedelta(hours=min(now-start, duration)/speed)
        result = advance_locked(run_id, target)
        if result['http_status'] != 200:
            iris.sql.exec('ROLLBACK')
        else:
            iris.sql.exec('COMMIT')
        return result
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise
