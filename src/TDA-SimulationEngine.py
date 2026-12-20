"""Play a timed .game file against the IRIS REST API."""
import argparse
from datetime import datetime, time as datetime_time, timedelta
import getpass
import heapq
import importlib.util
import json
import os
from pathlib import Path
import sys
import time
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

spec = importlib.util.spec_from_file_location('tda_game_rules', Path(__file__).with_name('TDA-GameRules.py'))
rules = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rules)
POLL_OFFSET = 0


def request(base, method, path, body=None, token=None):
    headers = {'Accept': 'application/json'}
    if body is not None:
        headers['Content-Type'] = 'application/json'
    if token:
        headers['Authorization'] = 'Bearer ' + token['access_token']
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode('utf-8')
    try:
        with urlopen(Request(base + path, data=data, headers=headers, method=method), timeout=10) as result:
            return json.load(result)
    except HTTPError as exc:
        if exc.code == 401 and token and token.get('refresh_token'):
            fresh = request(base, 'POST', '/refresh', {'grant_type': 'refresh_token', 'refresh_token': token['refresh_token']})
            token.update(fresh)
            return request(base, method, path, body, token)
        raise RuntimeError(f'{method} {path}: HTTP {exc.code}: {exc.read().decode("utf-8", "replace")}') from exc
    except (URLError, TimeoutError, ValueError) as exc:
        raise RuntimeError(f'{method} {path}: {exc}') from exc


def game_schedule(game, simulated_start):
    """Yield expiration, team attendance and file events in simulated time order."""
    config = game['game']
    speed = config['simulatedHourDurationSeconds']
    duration = config['realDurationSeconds']
    def expirations():
        yield 0, 0, 'expiration', simulated_start.date().isoformat()
        midnight = datetime.combine(simulated_start.date() + timedelta(days=1), datetime_time.min)
        while (midnight - simulated_start).total_seconds() / 3600 * speed <= duration:
            yield (midnight - simulated_start).total_seconds() / 3600, 0, 'expiration', midnight.date().isoformat()
            midnight += timedelta(days=1)
    def shifts():
        day = simulated_start.date()
        end = simulated_start + timedelta(hours=duration / speed)
        while day <= end.date():
            if day.weekday() < 5:
                for team, hour in ((1, 6), (2, 14)):
                    begin = datetime.combine(day, datetime_time(hour))
                    finish = begin + timedelta(hours=8)
                    if begin < simulated_start < finish:
                        step = 0
                    elif begin >= simulated_start:
                        step = (begin - simulated_start).total_seconds() / 3600
                    else:
                        continue
                    if step * speed <= duration:
                        yield step, 1, 'attendance', {'workDate': day.isoformat(), 'team': team}
            day += timedelta(days=1)
    def carrier_checks():
        day = simulated_start.date()
        end = simulated_start + timedelta(hours=duration / speed)
        while day <= end.date():
            at = datetime.combine(day, datetime_time(14))
            if day.weekday() < 5 and simulated_start <= at <= end:
                yield (at - simulated_start).total_seconds() / 3600, 2, 'carrier-warning', day.isoformat()
            day += timedelta(days=1)
    events = ((event['sendStep'], 3, 'event', event)
              for event in sorted(game['events'], key=lambda item: item['sendStep']))
    for step, _, kind, payload in heapq.merge(expirations(), shifts(), carrier_checks(), events, key=lambda item: (item[0], item[1])):
        yield step, kind, payload


def batch_reading_schedule(schedule):
    """Group only consecutive sensor events at exactly the same game step."""
    pending_step, pending = None, []
    for step, kind, payload in schedule:
        is_reading = kind == 'event' and payload['type'] == 'environment_reading'
        if pending and (not is_reading or step != pending_step or len(pending) == 20):
            yield pending_step, 'readings', pending
            pending_step, pending = None, []
        if is_reading:
            pending_step = step
            pending.append(payload)
        else:
            yield step, kind, payload
    if pending:
        yield pending_step, 'readings', pending


def wait_with_supplier_dispatch(target, base, run_id, token):
    """Poll due external events while waiting for the next local game event."""
    global POLL_OFFSET
    last_errors = {}
    operations = (
        ('supplier arrival', f'/game-runs/{run_id}/supplier-orders/process-arrivals'),
        ('carrier arrival', f'/game-runs/{run_id}/carrier-requests/process-arrivals'),
        ('supplier dispatch', f'/game-runs/{run_id}/supplier-orders/dispatch-due'),
        ('carrier dispatch', f'/game-runs/{run_id}/carrier-requests/dispatch-due'),
        ('warehouse work', f'/game-runs/{run_id}/warehouse-tasks/tick'),
        ('environment inspection', f'/game-runs/{run_id}/environment-inspections/process'),
        ('receiving', f'/game-runs/{run_id}/receiving/process'),
        ('preparation', f'/game-runs/{run_id}/preparations/process'),
        ('automatic carrier', f'/game-runs/{run_id}/carrier-requests/automatic'),
        ('carrier handover', f'/game-runs/{run_id}/carrier-requests/process-handovers'),
    )
    while True:
        remaining = target - time.monotonic()
        if remaining <= 0:
            return
        processed = False
        for _ in range(len(operations)):
            if time.monotonic() >= target:
                return
            operation, path = operations[POLL_OFFSET]
            POLL_OFFSET = (POLL_OFFSET + 1) % len(operations)
            try:
                result = request(base, 'POST', path, {}, token)
                last_errors.pop(operation, None)
                if operation == 'warehouse work' and result.get('completedTasks'):
                    print('Warehouse work completed: ' + ', '.join(result['completedTasks']), flush=True)
                if result.get('processed'):
                    if operation == 'supplier arrival':
                        print(f"Supplier shipment {result['shipmentId']} arrived; waiting for reception", flush=True)
                    elif operation == 'carrier arrival':
                        print(f"Carrier visit {result['visitEventId']} arrived; handover pending", flush=True)
                    elif operation == 'supplier dispatch':
                        print(f"Supplier order {result['orderId']} sent; expected arrival {result['arrivalAt']}", flush=True)
                    elif operation == 'carrier dispatch':
                        print(f"Carrier request {result['eventId']} sent; expected arrival {result['arrivalAt']}", flush=True)
                    elif operation == 'environment inspection':
                        print(f"Environmental inspection {result['eventId']}: {result['stage']}", flush=True)
                    elif operation == 'receiving':
                        print(f"Receiving {result['eventId']}: {result['stage']}", flush=True)
                    elif operation == 'preparation':
                        print(f"Package {result['packageId']}: {result['stage']}", flush=True)
                    elif operation == 'automatic carrier':
                        print(f"Automatic {result['visitType']} carrier request {result['eventId']} recorded", flush=True)
                    elif operation == 'carrier handover':
                        print(f"Carrier visit {result['visitEventId']}: {len(result['collectedPackages'])} packages handed over", flush=True)
                    processed = True
            except RuntimeError as exc:
                message = str(exc)
                if message != last_errors.get(operation):
                    print(operation + ' pending: ' + message, file=sys.stderr, flush=True)
                    last_errors[operation] = message
        if processed:
            continue
        remaining = target - time.monotonic()
        if remaining > 0:
            time.sleep(min(1.0, remaining))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('game', help='Path to a JSON .game file')
    parser.add_argument('--base-url', default=os.environ.get('TDA_TEST_BASE_URL', 'http://localhost:54774/api/compass/v1'))
    parser.add_argument('--user', default=os.environ.get('TDA_TEST_USER', 'TDA'))
    parser.add_argument('--expiration-inventory-id', help='Limit expiration checks to one inventory row for isolated test runs')
    args = parser.parse_args()
    game = rules.load_game(args.game)
    base = args.base_url.rstrip('/')
    password = os.environ.get('TDA_TEST_PASSWORD') or getpass.getpass('IRIS password: ')
    token = request(base, 'POST', '/login', {'user': args.user, 'password': password})
    config = game['game']
    # The server records the authoritative start and pickup times; monotonic time schedules requests.
    run = request(base, 'POST', '/game-runs', {'gameId': config['id'], 'durationSeconds': config['realDurationSeconds'], 'hourSeconds': config['simulatedHourDurationSeconds']}, token)
    run_id = run['runId']
    # Read the stored, millisecond-rounded epoch; it is the server's clock authority.
    run = request(base, 'GET', f'/game-runs/{run_id}', token=token)
    start = time.monotonic() - max(0, time.time() - run['startedEpoch'])
    print(f"Game {config['id']} started at {datetime.now().astimezone().isoformat()}, runId={run_id}", flush=True)
    print(f'Confirm pickups using POST /game-runs/{run_id}/orders/{{orderId}}/pickup', flush=True)
    simulated_start = datetime.fromisoformat(run['simulatedStart']).replace(
        microsecond=(round(run['startedEpoch'] * 1000) % 1000) * 1000)
    speed = config['simulatedHourDurationSeconds']
    for step, kind, payload in batch_reading_schedule(game_schedule(game, simulated_start)):
        target = start + step * speed
        wait_with_supplier_dispatch(target, base, run_id, token)
        if kind == 'expiration':
            expiration = {'asOf': payload, 'runId': run_id}
            if args.expiration_inventory_id:
                expiration['inventoryId'] = args.expiration_inventory_id
            result = request(base, 'POST', '/inventory/expiration-check', expiration, token)
            print(f"Expiration check {payload}: newBlocks={result['newBlocks']}", flush=True)
            comparison = request(base, 'POST', f'/game-runs/{run_id}/profitability/check', {}, token)
            if comparison['alertsCreated']:
                print(f"Profitability alerts: {comparison['alertsCreated']}", flush=True)
        elif kind == 'attendance':
            result = request(base, 'POST', f"/game-runs/{run_id}/attendance/{payload['workDate']}/{payload['team']}", {}, token)
            absent = sum(employee['status'] == 'ABSENT' for employee in result['employees'])
            print(f"Attendance team {payload['team']} on {payload['workDate']}: absent={absent}", flush=True)
            if result.get('recovered'):
                print(f"Attendance team {payload['team']} on {payload['workDate']} recovered after its shift", flush=True)
            comparison = request(base, 'POST', f'/game-runs/{run_id}/profitability/check', {}, token)
            if comparison['alertsCreated']:
                print(f"Profitability alerts: {comparison['alertsCreated']}", flush=True)
        elif kind == 'carrier-warning':
            result = request(base, 'POST', f'/game-runs/{run_id}/carrier-requests/daily-warning/{payload}', {}, token)
            if result['alertCreated']:
                print(f'No carrier visit planned on {payload}: alert created', flush=True)
        elif kind == 'readings':
            readings = []
            for item in payload:
                reading_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-game-reading:' + run_id + ':' + item['id']).hex
                observed = simulated_start + timedelta(hours=item['sendStep'])
                readings.append({'readingId': reading_id, 'areaId': item['areaId'],
                                 'observedAt': observed.strftime('%Y-%m-%d %H:%M:%S'),
                                 'temperature': item['temperature'], 'humidity': item['humidity'], 'source': 'SIM'})
            result = request(base, 'POST', '/environment-readings/batch', {'runId': run_id, 'readings': readings}, token)
            for item, outcome in zip(payload, result['readings']):
                print(f"Reading {item['id']}: newBlocks={outcome['newBlocks']}", flush=True)
        else:
            result = request(base, 'POST', f'/game-runs/{run_id}/orders', {'event': payload}, token)
            print(f"Order {payload['id']} sent: orderId={result['orderId']}", flush=True)
    wait_with_supplier_dispatch(start + config['realDurationSeconds'], base, run_id, token)
    orders = request(base, 'GET', f'/game-runs/{run_id}/orders', token=token)['orders']
    by_event = {order['eventId']: order for order in orders}
    total = 0
    customer_events = [event for event in game['events'] if event['type'] == 'customer_order']
    for event in customer_events:
        order = by_event.get(event['id'])
        if order is None:
            raise RuntimeError('Missing recorded order: ' + event['id'])
        pickup = order['pickupStep']
        points = rules.score_order(event['requestedDeliveryStep'], pickup)
        total += points
        print(f"{event['id']}: pickupStep={pickup}, points={points}/3")
    if customer_events:
        print(f"Score: {total}/{3 * len(customer_events)}")
    else:
        print('No customer orders to score.')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError, RuntimeError) as exc:
        print('Simulation failed:', exc, file=sys.stderr)
        sys.exit(1)
