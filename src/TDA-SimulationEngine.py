"""Play a timed .game file against the IRIS REST API."""
import argparse
from datetime import datetime
import getpass
import importlib.util
import json
import os
from pathlib import Path
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

spec = importlib.util.spec_from_file_location('tda_game_rules', Path(__file__).with_name('TDA-GameRules.py'))
rules = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rules)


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('game', help='Path to a JSON .game file')
    parser.add_argument('--base-url', default=os.environ.get('TDA_TEST_BASE_URL', 'http://localhost:54774/api/compass/v1'))
    parser.add_argument('--user', default=os.environ.get('TDA_TEST_USER', 'TDA'))
    args = parser.parse_args()
    game = rules.load_game(args.game)
    base = args.base_url.rstrip('/')
    password = os.environ.get('TDA_TEST_PASSWORD') or getpass.getpass('IRIS password: ')
    token = request(base, 'POST', '/login', {'user': args.user, 'password': password})
    config = game['game']
    # The server records the authoritative start and pickup times; monotonic time schedules requests.
    run = request(base, 'POST', '/game-runs', {'gameId': config['id'], 'durationSeconds': config['realDurationSeconds'], 'hourSeconds': config['simulatedHourDurationSeconds']}, token)
    run_id = run['runId']
    start = time.monotonic() - max(0, time.time() - run['startedEpoch'])
    print(f"Game {config['id']} started at {datetime.now().astimezone().isoformat()}, runId={run_id}", flush=True)
    print(f'Confirm pickups using POST /game-runs/{run_id}/orders/{{orderId}}/pickup', flush=True)
    events = sorted(game['events'], key=lambda event: event['sendStep'])
    for event in events:
        target = start + event['sendStep'] * config['simulatedHourDurationSeconds']
        delay = target - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        result = request(base, 'POST', f'/game-runs/{run_id}/orders', {'event': event}, token)
        print(f"Order {event['id']} sent: orderId={result['orderId']}", flush=True)
    remaining = start + config['realDurationSeconds'] - time.monotonic()
    if remaining > 0:
        time.sleep(remaining)
    orders = request(base, 'GET', f'/game-runs/{run_id}/orders', token=token)['orders']
    by_event = {order['eventId']: order for order in orders}
    total = 0
    for event in game['events']:
        order = by_event.get(event['id'])
        if order is None:
            raise RuntimeError('Missing recorded order: ' + event['id'])
        pickup = order['pickupStep']
        points = rules.score_order(event['requestedDeliveryStep'], pickup)
        total += points
        print(f"{event['id']}: pickupStep={pickup}, points={points}/3")
    print(f"Score: {total}/{3 * len(game['events'])}")


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError, RuntimeError) as exc:
        print('Simulation failed:', exc, file=sys.stderr)
        sys.exit(1)
