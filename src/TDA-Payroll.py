"""Read accrued payroll for recorded attendance; no accounting postings are made."""
from datetime import datetime, time as day_time, timedelta
from decimal import Decimal, ROUND_HALF_UP
import json
import time
import iris


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


def overlap_hours(begin, end, lower, upper):
    a, b = max(begin, lower), min(end, upper)
    if b <= a:
        return Decimal(0)
    duration = b - a
    microseconds = (duration.days * 86400 + duration.seconds) * 1000000 + duration.microseconds
    return Decimal(microseconds) / Decimal(3600000000)


def read(run_id):
    runs = query('SELECT StartedEpoch,DurationSeconds,HourSeconds,SettingsSnapshot FROM SC_Data.TDAGameRun WHERE ID=?', run_id)
    if not runs:
        return {'http_status': 404, 'error': 'Game run not found'}
    start_epoch, duration, speed, snapshot = runs[0]
    if not snapshot:
        return {'http_status': 409, 'error': 'Game has no settings snapshot'}
    start_epoch, duration, speed = float(start_epoch), float(duration), float(speed)
    now = time.time()
    if now < start_epoch:
        return {'http_status': 409, 'error': 'Game has not started'}
    start = datetime.fromtimestamp(start_epoch)
    end = start + timedelta(hours=min(now-start_epoch, duration)/speed)
    if (end.date()-start.date()).days > 3650:
        return {'http_status': 409, 'error': 'Payroll period exceeds the supported range'}
    settings = json.loads(str(snapshot))['settings']
    wage = Decimal(str(settings['BASE_HOURLY_WAGE']['value']))
    premium = Decimal(str(settings['OVERTIME_PREMIUM']['value']))
    if not wage.is_finite() or not premium.is_finite() or wage < 0 or premium < 0:
        raise ValueError('Invalid payroll settings')
    employees = query('SELECT ID,Name,TeamCode FROM SC_Data.TDAEmployee WHERE RunID=? ORDER BY TeamCode,TeamPosition', run_id)
    if not employees:
        return {'http_status': 409, 'error': 'Game has no employee roster'}
    attendance = {(str(employee), str(day)[:10]): (str(status), datetime.fromisoformat(str(started)))
                  for employee, day, status, started in query('SELECT EmployeeID,CAST(WorkDate AS VARCHAR(16)),Status,CAST(StartedAt AS VARCHAR(40)) FROM SC_Data.TDAAttendance WHERE RunID=?', run_id)}
    shifts = {(str(employee), str(day)[:10]): Decimal(str(hours))
              for employee, day, hours in query('SELECT EmployeeID,CAST(WorkDate AS VARCHAR(16)),PlannedHours FROM SC_Data.TDAEmployeeShift WHERE RunID=?', run_id)}
    output, missing = [], []
    for employee_id, name, team in employees:
        employee_id, team = str(employee_id), int(team)
        regular = overtime = Decimal(0)
        details = []
        day = start.date()
        while day <= end.date():
            if day.weekday() < 5:
                begin = datetime.combine(day, day_time(6 if team == 1 else 14))
                normal_end = begin + timedelta(hours=8)
                if begin < end and normal_end > start:
                    recorded = attendance.get((employee_id, day.isoformat()))
                    if recorded is None:
                        missing.append({'employeeId': employee_id, 'workDate': day.isoformat()})
                    else:
                        status, actual_start = recorded
                        if status not in ('PRESENT', 'ABSENT'):
                            raise ValueError('Invalid attendance status')
                        planned = shifts.get((employee_id, day.isoformat()), Decimal(8))
                        if planned < 8 or planned > 10 or planned * 2 != (planned * 2).to_integral_value():
                            raise ValueError('Invalid planned hours')
                        regular_day = overlap_hours(begin, normal_end, max(start, actual_start), end)
                        overtime_day = overlap_hours(normal_end, begin + timedelta(hours=float(planned)), max(start, actual_start), end) if status == 'PRESENT' else Decimal(0)
                        regular += regular_day
                        overtime += overtime_day
                        day_pay = (wage * (regular_day + overtime_day * (1 + premium))).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
                        details.append({'workDate': day.isoformat(), 'attendance': status,
                                        'regularHours': str(regular_day.quantize(Decimal('0.000001'))),
                                        'overtimeHours': str(overtime_day.quantize(Decimal('0.000001'))),
                                        'accruedPay': str(day_pay)})
            day += timedelta(days=1)
        amount = (wage * (regular + overtime * (1 + premium))).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
        output.append({'employeeId': employee_id, 'name': str(name), 'team': team,
                       'regularHours': str(regular.quantize(Decimal('0.000001'))),
                       'overtimeHours': str(overtime.quantize(Decimal('0.000001'))),
                       'accruedPay': str(amount), 'days': details})
    if missing:
        return {'http_status': 409, 'error': 'Attendance history is incomplete', 'missingAttendance': missing}
    total = sum((Decimal(item['accruedPay']) for item in output), Decimal(0))
    return {'http_status': 200, 'runId': run_id, 'asOf': end.strftime('%Y-%m-%d %H:%M:%S'),
            'currency': 'USD', 'accruedPayroll': str(total.quantize(Decimal('.01'))),
            'employees': output, 'accountingPosted': False}
