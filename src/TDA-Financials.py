"""Calculate financial totals from recorded game activity without inventing gaps."""
from datetime import datetime, date, time as day_time, timedelta
from decimal import Decimal, ROUND_HALF_UP
import importlib.util
import json
import time
import uuid
import iris

CENT = Decimal('.01')


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, '/opt/tda-python/' + filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def amount(value):
    return str(value.quantize(CENT, rounding=ROUND_HALF_UP))


def seconds_between(a, b):
    delta = b-a
    return Decimal((delta.days*86400 + delta.seconds)*1000000 + delta.microseconds) / Decimal(1000000)


def read(run_id, from_date='', to_date=''):
    runs = query('SELECT StartedEpoch,DurationSeconds,HourSeconds FROM SC_Data.TDAGameRun WHERE ID=?', run_id)
    if not runs:
        return {'http_status': 404, 'error': 'Game run not found'}
    start_epoch, duration, speed = map(float, runs[0])
    now = time.time()
    if now < start_epoch:
        return {'http_status': 409, 'error': 'Game has not started'}
    start = datetime.fromtimestamp(start_epoch)
    end = start + timedelta(hours=min(now-start_epoch, duration)/speed)
    try:
        first = date.fromisoformat(from_date) if from_date else start.date()
        last = date.fromisoformat(to_date) if to_date else end.date()
        if first > last:
            raise ValueError('fromDate must not be after toDate')
        period_start = max(start, datetime.combine(first, day_time.min))
        period_end = min(end, datetime.combine(last + timedelta(days=1), day_time.min))
    except (ValueError, OverflowError) as exc:
        return {'http_status': 400, 'error': str(exc)}
    if period_end < period_start:
        return {'http_status': 400, 'error': 'Period does not overlap the elapsed game'}
    incomplete = []
    unknown = set()
    storage_policy = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-storage-policy:' + str(run_id)).hex
    if not query("SELECT ID FROM SC_Data.TDASimulationEvent WHERE ID=? AND RunID=? AND EventType='STORAGE_POLICY' AND Status='ACTIVE'", storage_policy, run_id):
        incomplete.append('Game predates storage tracking')
        unknown.add('storage')
    daily = {}
    def add(day, key, value):
        daily.setdefault(day, {}).setdefault(key, Decimal(0))
        daily[day][key] += value
    segments = query('SELECT InventoryID,Quantity,UnitWeightKg,RateUSDPerKgHour,CAST(StartedAt AS VARCHAR(40)),CAST(EndedAt AS VARCHAR(40)),EndReason,TargetID FROM SC_Data.TDAStorageSegment WHERE RunID=?', run_id)
    open_quantities, segment_ids, storage_by_package, direct_storage_by_day = {}, set(), {}, {}
    eligible_storage_targets = {str(row[0]) for row in query("SELECT ID FROM SC_Data.TDAOrderPackage WHERE RunID=? AND Status IN ('READY','SHIPPED')", run_id)}
    for inventory, quantity, weight, rate, started, ended, reason, target in segments:
        inventory = str(inventory)
        segment_ids.add(inventory)
        quantity, weight, rate = Decimal(str(quantity)), Decimal(str(weight)), Decimal(str(rate))
        if quantity <= 0 or weight <= 0 or rate < 0:
            raise ValueError('Invalid storage segment')
        begin = datetime.fromisoformat(str(started))
        finish = datetime.fromisoformat(str(ended)) if ended else end
        if not ended:
            open_quantities[inventory] = open_quantities.get(inventory, Decimal(0)) + quantity
        if finish < begin:
            raise ValueError('Storage segment ends before it starts')
        cursor, finish = max(begin, start), min(finish, end)
        while cursor < finish:
            boundary = min(finish, datetime.combine(cursor.date()+timedelta(days=1), day_time.min))
            value = seconds_between(cursor, boundary)/Decimal(3600)*quantity*weight*rate
            add(cursor.date(), 'storage', value)
            if reason == 'PREPARATION' and target and str(target) in eligible_storage_targets:
                storage_by_package[str(target)] = storage_by_package.get(str(target), Decimal(0)) + value
                direct_storage_by_day[cursor.date()] = direct_storage_by_day.get(cursor.date(), Decimal(0)) + value
            cursor = boundary
    issues = query("SELECT ID,Payload FROM SC_Data.TDASimulationEvent WHERE RunID=? AND EventType='STORAGE_ISSUE' AND Status='OPEN'", run_id)
    if issues:
        incomplete.append('Some stock lacks complete storage tracking')
        unknown.add('storage')
    # Detect stock changes that bypassed this run's tracked workflows.
    physical = {str(uid): Decimal(str(qty)) for uid, qty in query("SELECT i.uid,i.quantity FROM SC_Data.ProductInventory i JOIN SC_Data.TDAStorageCell c ON c.ID=i.locationNumber WHERE i.quantity>0 AND c.AreaID IN ('A','B')")}
    ready = {}
    for stock, quantity in query("SELECT i.InventoryID,i.Quantity FROM SC_Data.TDAOrderPackageItem i JOIN SC_Data.TDAOrderPackage p ON p.ID=i.PackageID WHERE p.RunID=? AND p.Status='READY'", run_id):
        ready[str(stock)] = ready.get(str(stock), Decimal(0)) + Decimal(str(quantity))
    if any(physical.get(key, Decimal(0)) != open_quantities.get(key, Decimal(0)) + ready.get(key, Decimal(0)) for key in set(physical) | set(open_quantities) | set(ready)):
        incomplete.append('Shared stock changed outside the tracked run')
        unknown.add('storage')
    packages = {}
    rows = query("SELECT ID,OrderID,WeightKg,CAST(PickedUpAt AS VARCHAR(40)),ShipmentID FROM SC_Data.TDAOrderPackage WHERE RunID=? AND Status='SHIPPED'", run_id)
    for package, order, weight, picked, shipment in rows:
        if not picked or not shipment:
            incomplete.append('A shipped package lacks its pickup or shipment')
            unknown.update(('revenue', 'goodsSold'))
            continue
        picked = datetime.fromisoformat(str(picked))
        costs = query('SELECT Quantity,UnitPrice,Currency FROM SC_Data.TDAOrderPackageItem WHERE PackageID=?', package)
        sales = query('SELECT value,valueCurrency FROM SC_Data.SalesShipmentLine WHERE salesShipmentId=?', shipment)
        if not costs or any(currency != 'USD' or price in (None, '') for _, price, currency in costs):
            purchase = None
            incomplete.append('A shipped package lacks a USD purchase cost')
            unknown.add('goodsSold')
        else:
            purchase = sum((Decimal(str(qty))*Decimal(str(price)) for qty, price, _ in costs), Decimal(0)).quantize(CENT, rounding=ROUND_HALF_UP)
            add(picked.date(), 'goodsSold', purchase)
        if not sales or any(value in (None, '') or currency != 'USD' for value, currency in sales):
            revenue = None
            incomplete.append('A shipped package lacks USD sales revenue')
            unknown.add('revenue')
        else:
            revenue = sum((Decimal(str(value)) for value, _ in sales), Decimal(0))
            add(picked.date(), 'revenue', revenue)
        packages[str(package)] = {'packageId': str(package), 'orderId': str(order), 'pickedAt': picked,
                                  'weight': Decimal(str(weight)), 'revenue': revenue, 'purchase': purchase,
                                  'storage': storage_by_package.get(str(package), Decimal(0)), 'carrier': Decimal(0)}
    visits = query("SELECT ID,Payload FROM SC_Data.TDASimulationEvent WHERE RunID=? AND EventType='CARRIER_VISIT' AND Status='ARRIVED'", run_id)
    rules = load('tda_warehouse_rules', 'TDA-WarehouseRules.py')
    for event_id, raw in visits:
        event = json.loads(str(raw))
        if not event.get('actualArrival') or event.get('costIncurred') in (None, '') or event.get('currency') != 'USD':
            incomplete.append('A carrier visit lacks a USD arrival charge')
            unknown.add('carrier')
            continue
        arrived = datetime.fromisoformat(event['actualArrival'])
        cost = Decimal(str(event['costIncurred']))
        if not cost.is_finite() or cost < 0:
            raise ValueError('Invalid carrier cost')
        add(arrived.date(), 'carrier', cost)
        collected = event.get('collectedPackages', [])
        if collected:
            allocated = rules.allocate_amount(cost, [(str(item['packageId']), Decimal(str(item['weightKg']))) for item in collected])
            for package_id, share in allocated.items():
                if package_id in packages:
                    packages[package_id]['carrier'] += share
                else:
                    incomplete.append('A carrier allocation references an unavailable package')
                    unknown.add('carrier')
    environmental = query("SELECT ID,Payload FROM SC_Data.TDASimulationEvent WHERE RunID=? AND EventType='ENVIRONMENT_INSPECTION' AND Status IN ('PENDING','COMPLETED')", run_id)
    known_losses = set()
    for event_id, raw in environmental:
        event = json.loads(str(raw))
        if not event.get('inspectionCompletedAt'):
            continue
        for reason in ('ENVIRONMENT_DAMAGE', 'ENV_REPAIR_EXPIRED'):
            known_losses.add(uuid.uuid5(uuid.NAMESPACE_URL, 'tda-environment-loss:' + reason + ':' + str(event_id)).hex)
        count = int(event.get('quantityLost', 0)) + int(event.get('quantityRepairExpired', 0))
        if count:
            if event.get('unitPrice') in (None, '') or event.get('currency') != 'USD':
                incomplete.append('An environmental loss lacks a USD purchase cost')
                unknown.add('loss')
            else:
                add(datetime.fromisoformat(event['inspectionCompletedAt']).date(), 'loss', (Decimal(count)*Decimal(str(event['unitPrice']))).quantize(CENT, rounding=ROUND_HALF_UP))
    scoped_losses = query("SELECT Payload FROM SC_Data.TDASimulationEvent WHERE RunID=? AND EventType='EXPIRATION_LOSS' AND Status='COMPLETED'", run_id)
    for (raw,) in scoped_losses:
        event = json.loads(str(raw))
        known_losses.add(str(event['lossId']))
        if event.get('unitPrice') in (None, '') or event.get('currency') != 'USD':
            incomplete.append('An expiration loss lacks a USD purchase cost')
            unknown.add('loss')
        else:
            add(datetime.fromisoformat(event['occurredAt']).date(), 'loss', (Decimal(str(event['quantity']))*Decimal(str(event['unitPrice']))).quantize(CENT, rounding=ROUND_HALF_UP))
    for loss_id, inventory, occurred in query('SELECT uid,inventoryRecordId,CAST(occurredAt AS VARCHAR(40)) FROM SC_Data.InventoryLoss WHERE occurredAt>=CAST(? AS TIMESTAMP) AND occurredAt<=CAST(? AS TIMESTAMP)', start.strftime('%Y-%m-%d 00:00:00'), end.strftime('%Y-%m-%d %H:%M:%S.%f')):
        if str(inventory) in segment_ids and str(loss_id) not in known_losses:
            incomplete.append('A stock loss is not attributed to this game')
            unknown.add('loss')
    payroll = load('tda_payroll', 'TDA-Payroll.py').read(run_id)
    employees = []
    if payroll.get('http_status') != 200:
        incomplete.append('Payroll is incomplete because attendance or settings are missing')
        unknown.add('labor')
    else:
        employees = payroll['employees']
        for employee in employees:
            for day in employee['days']:
                add(date.fromisoformat(day['workDate']), 'labor', Decimal(day['accruedPay']))
    selected = {key: sum((values.get(key, Decimal(0)) for day, values in daily.items() if first <= day <= last), Decimal(0)).quantize(CENT, rounding=ROUND_HALF_UP) for key in ('revenue','goodsSold','loss','labor','storage','carrier')}
    # Allocate each week's paid labor to packages actually delivered that week.
    weekly_pay = {}
    employee_period = []
    for employee in employees:
        period_hours = period_pay = Decimal(0)
        for entry in employee['days']:
            work_day = date.fromisoformat(entry['workDate'])
            week = work_day.isocalendar()[:2]
            weekly_pay[week] = weekly_pay.get(week, Decimal(0)) + Decimal(entry['accruedPay'])
            if first <= work_day <= last:
                period_hours += Decimal(entry['regularHours']) + Decimal(entry['overtimeHours'])
                period_pay += Decimal(entry['accruedPay'])
        employee_period.append({'employeeId': employee['employeeId'], 'name': employee['name'], 'paidHours': period_hours, 'pay': period_pay})
    weekly_packages = {}
    for item in packages.values():
        week = item['pickedAt'].date().isocalendar()[:2]
        weekly_packages.setdefault(week, []).append(item)
    labor_by_package, shared_storage_by_package, loss_by_package = {}, {}, {}
    weekly_storage, weekly_direct, weekly_loss = {}, {}, {}
    for work_day, values in daily.items():
        week = work_day.isocalendar()[:2]
        weekly_storage[week] = weekly_storage.get(week, Decimal(0)) + values.get('storage', Decimal(0))
        weekly_loss[week] = weekly_loss.get(week, Decimal(0)) + values.get('loss', Decimal(0))
    for work_day, value in direct_storage_by_day.items():
        week = work_day.isocalendar()[:2]
        weekly_direct[week] = weekly_direct.get(week, Decimal(0)) + value
    for week, items in weekly_packages.items():
        weights = [(item['packageId'], item['weight']) for item in items]
        if 'labor' not in unknown:
            labor_by_package.update(rules.allocate_amount(weekly_pay.get(week, Decimal(0)), weights))
        if 'storage' not in unknown:
            shared = weekly_storage.get(week, Decimal(0)) - weekly_direct.get(week, Decimal(0))
            if shared < 0:
                raise ValueError('Direct storage allocation exceeds total storage')
            shared_storage_by_package.update(rules.allocate_amount(shared, weights))
        if 'loss' not in unknown:
            loss_by_package.update(rules.allocate_amount(weekly_loss.get(week, Decimal(0)), weights))
    # A missing monetary value means the total and profit are unknown, not zero.
    selected_packages = [p for p in packages.values() if first <= p['pickedAt'].date() <= last]
    result_packages = []
    for item in sorted(selected_packages, key=lambda x: (x['pickedAt'], x['packageId'])):
        labor = labor_by_package.get(item['packageId'])
        shared_storage = shared_storage_by_package.get(item['packageId'])
        allocated_loss = loss_by_package.get(item['packageId'])
        package_profit = None
        if item['revenue'] is not None and item['purchase'] is not None and labor is not None and shared_storage is not None and allocated_loss is not None and 'storage' not in unknown and 'carrier' not in unknown:
            package_profit = item['revenue'] - item['purchase'] - item['storage'].quantize(CENT, rounding=ROUND_HALF_UP) - shared_storage - allocated_loss - item['carrier'] - labor
        result_packages.append({'packageId': item['packageId'], 'orderId': item['orderId'], 'pickedAt': item['pickedAt'].strftime('%Y-%m-%d %H:%M:%S'),
                                'weightKg': str(item['weight']), 'revenue': None if item['revenue'] is None else amount(item['revenue']),
                                'goodsSoldCost': None if item['purchase'] is None else amount(item['purchase']),
                                'directStorageCost': None if 'storage' in unknown else amount(item['storage']),
                                'allocatedSharedStorageCost': None if shared_storage is None else amount(shared_storage),
                                'allocatedLossCost': None if allocated_loss is None else amount(allocated_loss),
                                'allocatedCarrierCost': None if 'carrier' in unknown else amount(item['carrier']),
                                'allocatedWeeklyLaborCost': None if labor is None else amount(labor),
                                'allocatedProfit': None if package_profit is None else amount(package_profit)})
    expense = sum((selected[key] for key in ('goodsSold','loss','labor','storage','carrier')), Decimal(0))
    complete = not incomplete
    # Allocate warehouse revenue and non-labor costs by each employee's paid hours.
    result_employees = []
    nonlabor = sum((selected[key] for key in ('goodsSold','loss','storage','carrier')), Decimal(0))
    hours = [(employee['employeeId'], employee['paidHours']) for employee in employee_period]
    if complete and sum((value for _, value in hours), Decimal(0)) > 0:
        revenue_shares = rules.allocate_amount(selected['revenue'], hours)
        nonlabor_shares = rules.allocate_amount(nonlabor, hours)
    else:
        revenue_shares = nonlabor_shares = {}
    for employee in employee_period:
        key = employee['employeeId']
        revenue_share, nonlabor_share = revenue_shares.get(key), nonlabor_shares.get(key)
        result_employees.append({'employeeId': key, 'name': employee['name'], 'paidHours': str(employee['paidHours']),
                                 'pay': amount(employee['pay']),
                                 'allocatedRevenue': None if revenue_share is None else amount(revenue_share),
                                 'allocatedNonLaborCost': None if nonlabor_share is None else amount(nonlabor_share),
                                 'allocatedProfit': None if revenue_share is None or nonlabor_share is None else amount(revenue_share - nonlabor_share - employee['pay'])})
    return {'http_status': 200, 'runId': run_id, 'fromDate': first.isoformat(), 'toDate': last.isoformat(),
            'asOf': end.strftime('%Y-%m-%d %H:%M:%S'), 'currency': 'USD', 'complete': complete,
            'incompleteReasons': sorted(set(incomplete)),
            'totals': {'revenue': None if 'revenue' in unknown else amount(selected['revenue']),
                       'goodsSoldCost': None if 'goodsSold' in unknown else amount(selected['goodsSold']),
                       'lossCost': None if 'loss' in unknown else amount(selected['loss']),
                       'laborCost': None if 'labor' in unknown else amount(selected['labor']),
                       'storageCost': None if 'storage' in unknown else amount(selected['storage']),
                       'carrierCost': None if 'carrier' in unknown else amount(selected['carrier']),
                       'totalCost': amount(expense) if complete else None,
                       'profit': amount(selected['revenue']-expense) if complete else None},
            'packages': result_packages, 'employees': result_employees,
            'allocationNotes': ['Weekly labor is allocated by delivered package weight; the current week can change.',
                                'Direct storage follows each package; other storage and losses in a delivery week are allocated by delivered weight. Weeks with no delivery remain warehouse costs.',
                                'Employee results allocate period revenue and non-labor costs by paid hours.']}


def read_consistent(run_id, from_date='', to_date=''):
    """Use the same run and stock locks as operational financial mutations."""
    iris.sql.exec('START TRANSACTION')
    try:
        if not query('SELECT ID FROM SC_Data.TDAGameRun WHERE ID=?', run_id):
            iris.sql.exec('ROLLBACK')
            return {'http_status': 404, 'error': 'Game run not found'}
        query('UPDATE SC_Data.TDAGameRun SET GameID=GameID WHERE ID=?', run_id)
        if not query("SELECT ID FROM SC_Data.TDAReservationControl WHERE ID='GLOBAL'"):
            query("INSERT INTO SC_Data.TDAReservationControl (ID,Revision) VALUES ('GLOBAL',0)")
        query("UPDATE SC_Data.TDAReservationControl SET Revision=Revision+1 WHERE ID='GLOBAL'")
        result = read(run_id, from_date, to_date)
        iris.sql.exec('COMMIT')
        return result
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise
