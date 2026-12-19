"""Generate provisional 90-day demand scenarios for the Holiday Rush demonstrator."""
import argparse
import json
from pathlib import Path
import random

DIFFICULTIES = {'easy': 1.0, 'hard': 3.0, 'catastrophic': 7.0}
ENVIRONMENT_SIGMAS = {'easy': (0.5, 2.0), 'hard': (2.0, 7.0), 'catastrophic': (5.0, 15.0)}
PRODUCTS = ('PROD-XMAS', 'PROD-FAITH', 'PROD-AID')


def build(difficulty, seed=None):
    if difficulty not in DIFFICULTIES:
        raise ValueError('Unknown difficulty')
    generator = random.Random(seed)
    sigma = DIFFICULTIES[difficulty]
    events = []
    for day in range(90):
        send = day * 24 + 12
        quantity = max(1, round(generator.gauss(10, sigma)))
        events.append({'id': 'order-' + str(day + 1).zfill(3), 'type': 'customer_order',
                       'sendStep': send, 'customerId': 'DAVOUT',
                       'requestedDeliveryStep': min(send + 24, 2160),
                       'lines': [{'productId': PRODUCTS[day % len(PRODUCTS)], 'quantity': quantity}]})
    # Read both indoor areas every six simulated hours; no outside weather is used.
    sensors = random.Random(None if seed is None else seed + 100000)
    temperature_sigma, humidity_sigma = ENVIRONMENT_SIGMAS[difficulty]
    for day in range(90):
        for hour in (0, 6, 12, 18):
            for area in ('A', 'B'):
                temperature = round(sensors.gauss(20, temperature_sigma), 2)
                humidity = round(min(100.0, max(0.0, sensors.gauss(50, humidity_sigma))), 2)
                events.append({'id': 'sensor-' + str(day + 1).zfill(3) + '-' + str(hour).zfill(2) + '-' + area,
                               'type': 'environment_reading', 'sendStep': day * 24 + hour,
                               'areaId': area, 'temperature': temperature, 'humidity': humidity})
    events.sort(key=lambda event: (event['sendStep'], event['id']))
    return {'game': {'id': 'tda-' + difficulty, 'description': 'Provisional 90-day ' + difficulty + ' demand scenario',
                     'simulatedStart': 'current-date-time', 'realDurationSeconds': 1800,
                     'simulatedHourDurationSeconds': 0.833, 'demandMean': 10,
                     'demandSigma': sigma, 'temperatureSigma': temperature_sigma, 'humiditySigma': humidity_sigma, 'scenarioSeed': seed}, 'events': events}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('difficulty', choices=DIFFICULTIES)
    parser.add_argument('output', type=Path)
    parser.add_argument('--seed', type=int)
    args = parser.parse_args()
    args.output.write_text(json.dumps(build(args.difficulty, args.seed), indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
