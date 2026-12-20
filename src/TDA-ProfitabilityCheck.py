"""Compare completed calendar periods and retain profitability decline alerts."""
from datetime import datetime, date, time as day_time, timedelta
from decimal import Decimal
import importlib.util
import json
import time
import uuid
import iris


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))



def period_pairs(game_start, now):
    spec = importlib.util.spec_from_file_location('tda_profit_rules', '/opt/tda-python/TDA-ProfitabilityRules.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.completed_pairs(game_start, now)


def process(run_id):
    iris.sql.exec('START TRANSACTION')
    try:
        runs = query('SELECT StartedEpoch,DurationSeconds,HourSeconds FROM SC_Data.TDAGameRun WHERE ID=?', run_id)
        if not runs:
            iris.sql.exec('ROLLBACK')
            return {'http_status': 404, 'error': 'Game run not found'}
        query('UPDATE SC_Data.TDAGameRun SET GameID=GameID WHERE ID=?', run_id)
        start, duration, speed = map(float, query('SELECT StartedEpoch,DurationSeconds,HourSeconds FROM SC_Data.TDAGameRun WHERE ID=?', run_id)[0])
        now = time.time()
        if now < start:
            iris.sql.exec('ROLLBACK')
            return {'http_status': 409, 'error': 'Game has not started'}
        game_start = datetime.fromtimestamp(start)
        simulated_now = game_start + timedelta(hours=min(now-start, duration)/speed)
        query("UPDATE SC_Data.TDAReservationControl SET Revision=Revision+1 WHERE ID='GLOBAL'")
        spec = importlib.util.spec_from_file_location('tda_financials', '/opt/tda-python/TDA-Financials.py')
        financials = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(financials)
        checked, alerts, deferred = [], [], []
        for kind, old_start, old_end, new_start, new_end in period_pairs(game_start, simulated_now):
            if len(checked) + len(deferred) >= 100:
                break
            marker = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-profit-check:' + str(run_id) + ':' + kind + ':' + new_start.isoformat()).hex
            if query('SELECT ID FROM SC_Data.TDASimulationEvent WHERE ID=?', marker):
                continue
            old = financials.read(run_id, old_start.isoformat(), old_end.isoformat())
            new = financials.read(run_id, new_start.isoformat(), new_end.isoformat())
            if old.get('http_status') != 200 or new.get('http_status') != 200 or not old.get('complete') or not new.get('complete'):
                deferred.append(kind)
                continue
            previous = {'WAREHOUSE': old['totals']['profit']}
            current = {'WAREHOUSE': new['totals']['profit']}
            previous.update({str(item['employeeId']): item['allocatedProfit'] for item in old['employees']})
            current.update({str(item['employeeId']): item['allocatedProfit'] for item in new['employees']})
            declines = []
            for subject in sorted(set(previous) & set(current)):
                before, after = previous[subject], current[subject]
                if before is None or after is None:
                    continue
                if Decimal(str(after)) < Decimal(str(before)):
                    alert_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-profit-alert:' + str(run_id) + ':' + kind + ':' + new_start.isoformat() + ':' + subject).hex
                    label = 'warehouse' if subject == 'WAREHOUSE' else 'employee ' + subject
                    message = ('Profitability declined for ' + label + ' in ' + kind.lower() + ' ' + new_start.isoformat() + ' to ' + new_end.isoformat() + ': USD ' + str(before) + ' to USD ' + str(after) + ' (game ' + str(run_id) + ').')
                    query('INSERT INTO SC_Data.TDAAlert (ID,AlertType,ProductID,Message,CreatedAt) VALUES (?,?,NULL,?,CURRENT_TIMESTAMP)', alert_id, 'PROFITABILITY_DECLINE', message)
                    declines.append(subject)
                    alerts.append(alert_id)
            payload = json.dumps({'period': kind, 'previousStart': old_start.isoformat(), 'previousEnd': old_end.isoformat(),
                                  'currentStart': new_start.isoformat(), 'currentEnd': new_end.isoformat(),
                                  'previous': previous, 'current': current, 'declines': declines}, separators=(',', ':'))
            if len(payload) > 4000:
                raise ValueError('Profitability comparison is too large')
            query('INSERT INTO SC_Data.TDASimulationEvent (ID,RunID,EventType,ScheduledAt,Status,Payload) VALUES (?,?,?,CAST(? AS TIMESTAMP),?,?)', marker, run_id, 'PROFIT_CHECK', simulated_now.strftime('%Y-%m-%d %H:%M:%S.%f'), 'COMPLETED', payload)
            checked.append(kind)
        iris.sql.exec('COMMIT')
        return {'http_status': 200, 'processed': len(checked), 'periods': checked, 'alertsCreated': len(alerts), 'deferred': deferred}
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise
