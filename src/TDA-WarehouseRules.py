"""Pure warehouse game rules. Times are naive simulated local datetimes.

Persistence, scheduling, locking and REST dispatch are separate responsibilities.
Rates and probabilities are supplied by the caller, never silently defaulted.
"""
from datetime import datetime, timedelta, time
from decimal import Decimal, ROUND_HALF_UP


def decimal_value(value, name, minimum=None):
    result = Decimal(str(value))
    if not result.is_finite() or (minimum is not None and result < minimum):
        raise ValueError('Invalid ' + name)
    return result


def sample_quantity(quantity):
    """Two percent of whole received items; a half-item rounds upward."""
    if isinstance(quantity, bool):
        raise ValueError('Invalid sample quantity')
    count = decimal_value(quantity, 'sample quantity', Decimal(0))
    if count != count.to_integral_value():
        raise ValueError('Samples require a whole number of items')
    return int((count * Decimal('0.02')).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def working_day(day):
    return day.weekday() < 5


def next_workday(day):
    day += timedelta(days=1)
    while not working_day(day):
        day += timedelta(days=1)
    return day


def carrier_arrival(requested_at, delay_seconds):
    """Return (arrival, missed_days); a missed visit has no charge.

    A request at 16:30 qualifies for same-day service. A drawn arrival after
    18:00 is missed; the next business day requires a fresh delay from 09:00.
    The caller supplies one delay per attempt and persists its random draws.
    """
    if requested_at.tzinfo is not None:
        raise ValueError('Use simulated local time without timezone')
    delays = iter(delay_seconds)
    day = requested_at.date()
    if not working_day(day):
        while not working_day(day):
            day += timedelta(days=1)
        start = datetime.combine(day, time(9))
    elif requested_at.time() > time(16, 30):
        day = next_workday(day)
        start = datetime.combine(day, time(9))
    else:
        start = max(requested_at, datetime.combine(day, time(9)))
    missed = []
    while True:
        try:
            seconds = decimal_value(next(delays), 'carrier delay')
        except StopIteration as exc:
            raise ValueError('A delay is required for every carrier attempt') from exc
        if not Decimal(3600) <= seconds <= Decimal(10800):
            raise ValueError('Carrier delay must be between one and three hours')
        arrival = start + timedelta(seconds=float(seconds))
        if arrival <= datetime.combine(start.date(), time(18)):
            return arrival, missed
        missed.append(start.date())
        start = datetime.combine(next_workday(start.date()), time(9))


def automatic_pickups(weights, capacity):
    """Plan full standard loads and dedicated oversized packages.

    The input is forecast, unassigned package weights, not actual pickup.
    Packages are indivisible. A greedy plan is intentionally not an optimal
    bin-packing solver; unscheduled packages remain eligible for later calls.
    """
    limit = decimal_value(capacity, 'capacity', Decimal('0.001'))
    remaining = [(key, decimal_value(weight, 'weight', Decimal('0.001'))) for key, weight in weights]
    if len({key for key, _ in remaining}) != len(remaining):
        raise ValueError('Package identifiers must be unique')
    oversized = [key for key, weight in remaining if weight > limit]
    standard = [(key, weight) for key, weight in remaining if weight <= limit]
    # Forecast threshold creates one standard visit per capacity of total weight;
    # exact package selection is done on arrival, not reserved at forecast time.
    count = int(sum((weight for _, weight in standard), Decimal(0)) // limit)
    return {'oversized': oversized, 'standardVisits': count,
            'unallocatedForecastKg': sum((weight for _, weight in standard), Decimal(0)) - count * limit}


def select_ready_packages(packages, capacity):
    """Select (id, order time, weight) oldest order first, skipping packages that do not fit."""
    remaining = decimal_value(capacity, 'capacity', Decimal('0.001'))
    selected = []
    for package_id, order_time, weight in sorted(packages, key=lambda x: (x[1], str(x[0]))):
        weight = decimal_value(weight, 'weight', Decimal('0.001'))
        if weight <= remaining:
            selected.append(package_id)
            remaining -= weight
    return selected


def overtime_pay(hours, hourly_rate, premium):
    hours = decimal_value(hours, 'hours', Decimal(0))
    rate = decimal_value(hourly_rate, 'hourly rate', Decimal(0))
    premium = decimal_value(premium, 'premium', Decimal(0))
    if hours > 10 or hours * 2 != (hours * 2).to_integral_value():
        raise ValueError('Hours must be half-hour increments up to ten')
    return min(hours, Decimal(8)) * rate + max(hours - 8, Decimal(0)) * rate * (1 + premium)


def work_progress(remaining_kg, employees, hours, rate):
    remaining = decimal_value(remaining_kg, 'remaining weight', Decimal(0))
    hours = decimal_value(hours, 'hours', Decimal(0))
    rate = decimal_value(rate, 'rate', Decimal(0))
    if not isinstance(employees, int) or isinstance(employees, bool) or employees < 0:
        raise ValueError('Invalid employee count')
    return max(Decimal(0), remaining - employees * hours * rate)


def inspection_result(draw, loss_probability, repair_probability):
    draw = decimal_value(draw, 'draw', Decimal(0))
    loss = decimal_value(loss_probability, 'loss probability', Decimal(0))
    repair = decimal_value(repair_probability, 'repair probability', Decimal(0))
    if draw >= 1 or loss + repair > 1:
        raise ValueError('Invalid probability or draw')
    return 'LOSS' if draw < loss else 'REPAIR' if draw < loss + repair else 'GOOD'


def absence_probability(overtime_hours, baseline, increase_per_hour):
    """Linear, capped probability; all coefficients must be configured per run."""
    overtime = decimal_value(overtime_hours, 'overtime', Decimal(0))
    baseline = decimal_value(baseline, 'baseline', Decimal(0))
    increment = decimal_value(increase_per_hour, 'increase', Decimal(0))
    if baseline > 1:
        raise ValueError('Baseline must not exceed one')
    return min(Decimal(1), baseline + overtime * increment)


def package_labor_cost(weekly_pay, delivered_kg, package_kg):
    pay = decimal_value(weekly_pay, 'weekly pay', Decimal(0))
    total = decimal_value(delivered_kg, 'delivered weight', Decimal(0))
    weight = decimal_value(package_kg, 'package weight', Decimal(0))
    if total == 0 or weight > total:
        raise ValueError('Delivered weight must be positive and include the package')
    return pay * weight / total


def employee_profitability(revenue, shared_cost, paid_hours, employee_labor_costs):
    """Allocate revenue and non-labor costs by paid hours; subtract individual wages.

    Allocation rounds monetary totals once and preserves every cent. When no
    paid hours exist the warehouse keeps the result, with no employee allocation.
    """
    wages = dict(employee_labor_costs)
    hours = list(paid_hours)
    if len(wages) != len(employee_labor_costs) or set(wages) != {key for key, _ in hours}:
        raise ValueError('Hours and wages must identify the same employees')
    if sum((decimal_value(value, 'paid hours', Decimal(0)) for _, value in hours), Decimal(0)) == 0:
        return {}
    revenue_share = allocate_amount(revenue, hours)
    cost_share = allocate_amount(shared_cost, hours)
    return {key: revenue_share[key] - cost_share[key] - decimal_value(wages[key], 'wages', Decimal(0)) for key, _ in hours}


def allocate_amount(amount, weights):
    """Allocate cents exactly by largest fractional remainder, deterministic on input order."""
    value = decimal_value(amount, 'amount', Decimal(0)).quantize(Decimal('.01'), rounding=ROUND_HALF_UP)
    entries = [(key, decimal_value(weight, 'weight', Decimal(0))) for key, weight in weights]
    total = sum((weight for _, weight in entries), Decimal(0))
    if len({key for key, _ in entries}) != len(entries) or total <= 0:
        raise ValueError('Unique recipients and positive total weight required')
    cents = int(value * 100)
    exact = [Decimal(cents) * weight / total for _, weight in entries]
    portions = [int(x) for x in exact]
    order = sorted(range(len(entries)), key=lambda i: (-(exact[i] - portions[i]), i))
    for i in order[:cents - sum(portions)]:
        portions[i] += 1
    return {entries[i][0]: Decimal(portions[i]) / 100 for i in range(len(entries))}
