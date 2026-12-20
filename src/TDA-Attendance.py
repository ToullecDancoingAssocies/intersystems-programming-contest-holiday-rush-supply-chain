"""Persist one attendance outcome per employee and simulated workday."""
from datetime import date, datetime, time as day_time, timedelta
from decimal import Decimal, InvalidOperation
import json
import random
import time
import uuid
import iris

RANDOM = random.SystemRandom()


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


def history(employee_id, team, start, day):
    begin = max(start.date(), day - timedelta(days=28))
    rows = query('SELECT CAST(a.WorkDate AS VARCHAR(16)),a.Status,CAST(a.AbsentUntil AS VARCHAR(16)),s.PlannedHours '
                 'FROM SC_Data.TDAAttendance a LEFT JOIN SC_Data.TDAEmployeeShift s ON s.EmployeeID=a.EmployeeID AND s.WorkDate=a.WorkDate '
                 'WHERE a.EmployeeID=? AND a.WorkDate>=CAST(? AS DATE) AND a.WorkDate<CAST(? AS DATE)', employee_id, begin.isoformat(), day.isoformat())
    previous = {date.fromisoformat(str(row[0])[:10]): row for row in rows}
    current = begin
    while current < day:
        normal_end = datetime.combine(current, day_time(14 if team == 1 else 22))
        if current.weekday() < 5 and normal_end > start and current not in previous:
            raise ValueError('Attendance history is incomplete; recover missed shifts before continuing')
        current += timedelta(days=1)
    overtime = Decimal(0)
    for workday, row in previous.items():
        if row[1] != 'PRESENT':
            continue
        hours = Decimal(str(row[3])) if row[3] not in (None, '') else Decimal(8)
        normal_end = datetime.combine(workday, day_time(14 if team == 1 else 22))
        planned_end = normal_end + timedelta(hours=float(max(Decimal(0), hours - 8)))
        overtime += Decimal(str(max(0.0, (planned_end - max(normal_end, start)).total_seconds() / 3600)))
    return overtime, previous


def process(run_id, work_date, team_text):
    try:
        day = date.fromisoformat(work_date)
        if str(team_text) not in ('1', '2') or day.weekday() >= 5:
            raise ValueError('A working day and team 1 or 2 are required')
        team = int(team_text)
        iris.sql.exec('START TRANSACTION')
        try:
            query('UPDATE SC_Data.TDAGameRun SET GameID=GameID WHERE ID=?', run_id)
            runs = query('SELECT StartedEpoch,DurationSeconds,HourSeconds,SettingsSnapshot FROM SC_Data.TDAGameRun WHERE ID=?', run_id)
            if not runs:
                iris.sql.exec('ROLLBACK')
                return {'http_status': 404, 'error': 'Game run not found'}
            employees = query('SELECT ID,Name FROM SC_Data.TDAEmployee WHERE RunID=? AND TeamCode=? ORDER BY TeamPosition', run_id, team)
            if not employees:
                raise ValueError('Game team has no employees')
            recorded = []
            for employee_id, _ in employees:
                existing = query('SELECT Status,CAST(AbsentUntil AS VARCHAR(16)) FROM SC_Data.TDAAttendance WHERE EmployeeID=? AND WorkDate=CAST(? AS DATE)', employee_id, day.isoformat())
                if existing:
                    recorded.append({'employeeId': employee_id, 'status': existing[0][0], 'absentUntil': existing[0][1] or None, 'duplicate': True})
            if len(recorded) == len(employees):
                iris.sql.exec('COMMIT')
                return {'http_status': 200, 'runId': run_id, 'workDate': day.isoformat(), 'team': team, 'employees': recorded}
            start_epoch, duration, speed, snapshot = runs[0]
            start_epoch, duration, speed = float(start_epoch), float(duration), float(speed)
            now = time.time()
            if not start_epoch <= now <= start_epoch + duration:
                iris.sql.exec('ROLLBACK')
                return {'http_status': 409, 'error': 'Game is not active'}
            start = datetime.fromtimestamp(start_epoch)
            simulated_now = start + timedelta(hours=(now-start_epoch)/speed)
            shift_start = datetime.combine(day, day_time(6 if team == 1 else 14))
            shift_end = datetime.combine(day, day_time(14 if team == 1 else 22))
            if shift_end <= start or simulated_now < shift_start:
                iris.sql.exec('ROLLBACK')
                return {'http_status': 409, 'error': 'Attendance shift is outside the elapsed game period'}
            recovered = simulated_now >= shift_end
            if recovered:
                clock_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-work-clock:' + str(run_id)).hex
                clocks = query('SELECT CAST(ScheduledAt AS VARCHAR(40)) FROM SC_Data.TDASimulationEvent WHERE ID=? AND EventType=?', clock_id, 'WORK_CLOCK')
                if not clocks:
                    iris.sql.exec('ROLLBACK')
                    return {'http_status': 409, 'error': 'Cannot recover attendance without the work clock'}
                clock = datetime.fromisoformat(str(clocks[0][0]))
                if clock > max(start, shift_start):
                    limit = min(clock, shift_end)
                    tasks = query("SELECT COUNT(*) FROM SC_Data.TDAWarehouseTask WHERE RunID=? AND Status<>'CANCELLED' AND CreatedAt<CAST(? AS TIMESTAMP)", run_id, limit.strftime('%Y-%m-%d %H:%M:%S.%f'))
                    if int(tasks[0][0]):
                        iris.sql.exec('ROLLBACK')
                        return {'http_status': 409, 'error': 'Cannot recover attendance after affected work was advanced'}
            if not snapshot:
                iris.sql.exec('ROLLBACK')
                return {'http_status': 409, 'error': 'Game has no settings snapshot'}
            settings = json.loads(str(snapshot))['settings']
            baseline = Decimal(str(settings['ABSENCE_BASE_PROBABILITY']['value']))
            increment = Decimal(str(settings['ABSENCE_INCREASE_PER_OVERTIME_HOUR']['value']))
            if not baseline.is_finite() or not increment.is_finite() or not 0 <= baseline <= 1 or not 0 <= increment <= 1:
                raise ValueError('Invalid absence settings')
            results = []
            for employee_id, name in employees:
                existing = query('SELECT Status,CAST(AbsentUntil AS VARCHAR(16)) FROM SC_Data.TDAAttendance WHERE EmployeeID=? AND WorkDate=CAST(? AS DATE)', employee_id, day.isoformat())
                if existing:
                    results.append({'employeeId': employee_id, 'status': existing[0][0], 'absentUntil': existing[0][1] or None, 'duplicate': True})
                    continue
                overtime, previous = history(employee_id, team, start, day)
                absent_until = None
                for previous_day in sorted(previous, reverse=True):
                    row = previous[previous_day]
                    if row[1] == 'ABSENT' and row[2]:
                        until = date.fromisoformat(str(row[2])[:10])
                        if until >= day:
                            absent_until = until
                        break
                probability = min(Decimal(1), baseline + overtime * increment)
                draw = None
                if absent_until is None:
                    draw = Decimal(RANDOM.randrange(100000000)) / Decimal(100000000)
                    if draw < probability:
                        absent_until = day + timedelta(days=RANDOM.randint(1, 3) - 1)
                status = 'ABSENT' if absent_until else 'PRESENT'
                uid = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-attendance:' + str(employee_id) + ':' + day.isoformat()).hex
                # Literal NULL is required for optional SQL fields in Embedded Python.
                values = [uid, run_id, employee_id, day.isoformat(), status,
                          absent_until.isoformat() if absent_until else None,
                          str(probability) if draw is not None else None,
                          str(draw) if draw is not None else None, str(overtime),
                          max(start, shift_start).strftime('%Y-%m-%d %H:%M:%S'),
                          simulated_now.strftime('%Y-%m-%d %H:%M:%S')]
                expressions = ['?', '?', '?', 'CAST(? AS DATE)', '?',
                               'CAST(? AS DATE)' if absent_until else 'NULL',
                               '?' if draw is not None else 'NULL', '?' if draw is not None else 'NULL',
                               '?', 'CAST(? AS TIMESTAMP)', 'CAST(? AS TIMESTAMP)']
                query('INSERT INTO SC_Data.TDAAttendance (ID,RunID,EmployeeID,WorkDate,Status,AbsentUntil,Probability,Draw,OvertimeHistory,StartedAt,DecidedAt) VALUES (' + ','.join(expressions) + ')', *(value for value in values if value is not None))
                if absent_until and draw is not None:
                    query("INSERT INTO SC_Data.TDAAlert (ID,AlertType,ProductID,Message,CreatedAt) VALUES (?, ?, NULL, ?, CURRENT_TIMESTAMP)",
                          uuid.uuid4().hex, 'STAFF_ABSENCE', str(name) + ' (' + str(employee_id) + ') is absent through ' + absent_until.isoformat() + '.')
                results.append({'employeeId': employee_id, 'status': status,
                                'absentUntil': absent_until.isoformat() if absent_until else None, 'duplicate': False})
            iris.sql.exec('COMMIT')
            return {'http_status': 200, 'runId': run_id, 'workDate': day.isoformat(), 'team': team, 'recovered': recovered, 'employees': results}
        except Exception:
            iris.sql.exec('ROLLBACK')
            raise
    except (ValueError, KeyError, TypeError, InvalidOperation, OverflowError, json.JSONDecodeError) as exc:
        return {'http_status': 400, 'error': str(exc)}


def get(run_id, work_date):
    try:
        day = date.fromisoformat(work_date)
        if not query('SELECT ID FROM SC_Data.TDAGameRun WHERE ID=?', run_id):
            return {'http_status': 404, 'error': 'Game run not found'}
        rows = query('SELECT EmployeeID,Status,CAST(AbsentUntil AS VARCHAR(16)),OvertimeHistory FROM SC_Data.TDAAttendance WHERE RunID=? AND WorkDate=CAST(? AS DATE) ORDER BY EmployeeID', run_id, day.isoformat())
        return {'http_status': 200, 'runId': run_id, 'workDate': day.isoformat(),
                'employees': [{'employeeId': row[0], 'status': row[1], 'absentUntil': row[2] or None,
                               'overtimeHistoryHours': str(row[3])} for row in rows]}
    except (ValueError, TypeError):
        return {'http_status': 400, 'error': 'Invalid work date'}
