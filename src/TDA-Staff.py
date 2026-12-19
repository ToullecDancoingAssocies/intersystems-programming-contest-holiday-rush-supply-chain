"""Run-specific employee overtime instructions; attendance is separate."""
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
import importlib.util
import json
import time as wall_time
import uuid
import iris


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


def handle(action, run_id, employee_id, work_date, body):
    try:
        day = date.fromisoformat(work_date)
        if day.weekday() >= 5:
            raise ValueError('Warehouse is closed on weekends')
        run = query('SELECT StartedEpoch,DurationSeconds,HourSeconds FROM SC_Data.TDAGameRun WHERE ID=?', run_id)
        if not run:
            return {'http_status': 404, 'error': 'Game run not found'}
        employee = query('SELECT TeamCode FROM SC_Data.TDAEmployee WHERE ID=? AND RunID=?', employee_id, run_id)
        if not employee:
            return {'http_status': 404, 'error': 'Employee not found in game'}
        start, duration, speed = map(float, run[0])
        now = wall_time.time()
        simulated_start = datetime.fromtimestamp(start)
        simulated_now = simulated_start + timedelta(hours=(now - start) / speed)
        simulated_end = simulated_start + timedelta(hours=duration / speed)
        if day < simulated_start.date() or day > simulated_end.date():
            raise ValueError('Work date is outside the game')
        if action == 'get':
            rows = query('SELECT PlannedHours FROM SC_Data.TDAEmployeeShift WHERE EmployeeID=? AND WorkDate=CAST(? AS DATE)', employee_id, day.isoformat())
            return {'http_status': 200, 'runId': run_id, 'employeeId': employee_id,
                    'workDate': day.isoformat(), 'plannedHours': str(rows[0][0]) if rows else '8',
                    'attendanceRecorded': False}
        data = json.loads(body)
        if not isinstance(data, dict) or set(data) != {'plannedHours'} or isinstance(data['plannedHours'], bool):
            raise ValueError('Provide plannedHours')
        hours = Decimal(str(data['plannedHours']))
        if not hours.is_finite() or hours < 8 or hours > 10 or hours * 2 != (hours * 2).to_integral_value():
            raise ValueError('plannedHours must be 8 to 10 in half-hour increments')
        if now < start or now > start + duration:
            return {'http_status': 409, 'error': 'Game is not active'}
        if simulated_now.weekday() >= 5 or not time(6) <= simulated_now.time() < time(14):
            return {'http_status': 409, 'error': 'Sam is not present to issue an instruction'}
        shift_end = datetime.combine(day, time(14 if int(employee[0][0]) == 1 else 22))
        if simulated_now >= shift_end:
            return {'http_status': 409, 'error': 'Overtime has already begun or the shift has passed'}
        key = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-shift:' + employee_id + ':' + day.isoformat()).hex
        iris.sql.exec('START TRANSACTION')
        try:
            # Serialize instructions for this run, including simultaneous first inserts.
            query('UPDATE SC_Data.TDAGameRun SET GameID=GameID WHERE ID=?', run_id)
            locked_now = wall_time.time()
            locked_simulated_now = simulated_start + timedelta(hours=(locked_now - start) / speed)
            if (locked_now < start or locked_now > start + duration or locked_simulated_now.weekday() >= 5
                    or not time(6) <= locked_simulated_now.time() < time(14) or locked_simulated_now >= shift_end):
                iris.sql.exec('ROLLBACK')
                return {'http_status': 409, 'error': 'Instruction window has closed'}
            if query("SELECT ID FROM SC_Data.TDAWarehouseTask WHERE RunID=? AND Status IN ('WAITING','ACTIVE')", run_id):
                spec = importlib.util.spec_from_file_location('tda_work_scheduler', '/opt/tda-python/TDA-WorkScheduler.py')
                scheduler = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(scheduler)
                settled = scheduler.advance_locked(run_id, locked_simulated_now)
                if settled['http_status'] != 200 or settled.get('needsAttendance'):
                    iris.sql.exec('ROLLBACK')
                    return {'http_status': 409, 'error': 'Settle existing work and attendance before changing hours'}
            rows = query('SELECT ID FROM SC_Data.TDAEmployeeShift WHERE EmployeeID=? AND WorkDate=CAST(? AS DATE)', employee_id, day.isoformat())
            stamp = locked_simulated_now.strftime('%Y-%m-%d %H:%M:%S')
            if rows:
                query('UPDATE SC_Data.TDAEmployeeShift SET PlannedHours=?,InstructedAt=CAST(? AS TIMESTAMP) WHERE ID=?', str(hours), stamp, rows[0][0])
            else:
                query('INSERT INTO SC_Data.TDAEmployeeShift (ID,RunID,EmployeeID,WorkDate,PlannedHours,InstructedAt) VALUES (?,?,?,CAST(? AS DATE),?,CAST(? AS TIMESTAMP))', key, run_id, employee_id, day.isoformat(), str(hours), stamp)
            iris.sql.exec('COMMIT')
        except Exception:
            iris.sql.exec('ROLLBACK')
            raise
        return {'http_status': 200, 'runId': run_id, 'employeeId': employee_id,
                'workDate': day.isoformat(), 'plannedHours': str(hours), 'instructedAt': stamp}
    except (ValueError, TypeError, InvalidOperation, json.JSONDecodeError, OverflowError) as exc:
        return {'http_status': 400, 'error': str(exc)}
