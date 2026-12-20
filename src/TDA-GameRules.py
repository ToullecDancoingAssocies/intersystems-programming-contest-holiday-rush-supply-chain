"""Validation and scoring rules for timed .game simulations."""
import json
import math
from decimal import Decimal
from pathlib import Path


def _number(value, name, minimum=0, strict=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f'{name} must be a finite number')
    if value < minimum or (strict and value == minimum):
        raise ValueError(f'{name} is outside the permitted range')
    return value


def load_game(path):
    with Path(path).open(encoding='utf-8-sig') as stream:
        data = json.load(stream)
    return validate_game(data)


def validate_game(data):
    if not isinstance(data, dict) or not isinstance(data.get('game'), dict):
        raise ValueError('game must be an object')
    game = data['game']
    if not isinstance(game.get('id'), str) or not game['id'].strip():
        raise ValueError('game.id is required')
    if game.get('simulatedStart') != 'current-date-time':
        raise ValueError('only simulatedStart current-date-time is supported')
    duration = _number(game.get('realDurationSeconds'), 'realDurationSeconds', strict=True)
    speed = _number(game.get('simulatedHourDurationSeconds'), 'simulatedHourDurationSeconds', strict=True)
    if any(value > 604800 or Decimal(str(value)).quantize(Decimal('.001')) != Decimal(str(value)) for value in (duration, speed)):
        raise ValueError('game duration and simulated hour must be at most 604800 seconds with at most three decimal places')
    events = data.get('events')
    if not isinstance(events, list) or not events:
        raise ValueError('events must be a non-empty array')
    ids = set()
    for event in events:
        if not isinstance(event, dict) or event.get('type') not in ('customer_order', 'environment_reading'):
            raise ValueError('unsupported event type')
        event_id = event.get('id')
        if not isinstance(event_id, str) or not event_id.strip() or event_id in ids:
            raise ValueError('event IDs must be unique non-empty strings')
        ids.add(event_id)
        send = _number(event.get('sendStep'), 'sendStep')
        if send * speed > duration:
            raise ValueError('event must be sent before game end')
        if event['type'] == 'environment_reading':
            if event.get('areaId') not in ('A', 'B'):
                raise ValueError('environment readings require area A or B')
            temperature = _number(event.get('temperature'), 'temperature', minimum=-273.15)
            humidity = _number(event.get('humidity'), 'humidity')
            if temperature > 9999.99 or humidity > 100:
                raise ValueError('environment reading is outside the permitted range')
            if round(temperature, 2) != temperature or round(humidity, 2) != humidity:
                raise ValueError('environment readings must have at most two decimals')
            continue
        due = _number(event.get('requestedDeliveryStep'), 'requestedDeliveryStep', strict=True)
        if send > due or send * speed > duration:
            raise ValueError('order must be sent by its deadline and before game end')
        if not isinstance(event.get('customerId'), str) or not event['customerId'].strip():
            raise ValueError('customerId is required')
        lines = event.get('lines')
        if not isinstance(lines, list) or not lines:
            raise ValueError('order lines must be a non-empty array')
        for line in lines:
            if not isinstance(line, dict) or not isinstance(line.get('productId'), str) or not line['productId'].strip():
                raise ValueError('each line requires a productId')
            _number(line.get('quantity'), 'quantity', strict=True)
    return data


def score_order(requested_step, pickup_step):
    """Score a complete confirmed pickup; both steps are measured from game start."""
    _number(requested_step, 'requestedDeliveryStep', strict=True)
    if pickup_step is None:
        return 0
    _number(pickup_step, 'pickupStep')
    if pickup_step < requested_step:
        return 3
    if pickup_step <= 2 * requested_step:
        return 1
    return 0

