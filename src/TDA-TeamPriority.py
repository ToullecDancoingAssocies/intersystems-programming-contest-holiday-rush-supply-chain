"""Read and update Sam's per-team reception/preparation preference."""
from datetime import datetime, time as day_time, timedelta
import importlib.util
import json
import time
import iris


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


def handle(action, run_id, team_text, body, user):
    try:
        if action == 'get':
            if not query('SELECT ID FROM SC_Data.TDAGameRun WHERE ID=?', run_id):
                return {'http_status': 404, 'error': 'Game run not found'}
            rows = query('SELECT TeamCode,Priority,CAST(EffectiveAt AS VARCHAR(32)),UpdatedBy FROM SC_Data.TDATeamPriority WHERE RunID=? ORDER BY TeamCode', run_id)
            if not rows:
                return {'http_status': 409, 'error': 'Legacy game has no team priorities'}
            return {'http_status': 200, 'runId': run_id, 'teams': [{'team': int(t), 'priority': p,
                    'effectiveAt': str(stamp), 'updatedBy': author} for t, p, stamp, author in rows]}
        if str(team_text) not in ('1', '2'):
            raise ValueError('team must be 1 or 2')
        if not isinstance(user, str) or not user or len(user) > 128:
            raise ValueError('Invalid instruction author')
        data = json.loads(body)
        if not isinstance(data, dict) or set(data) != {'priority'} or data['priority'] not in ('RECEPTION', 'PREPARATION'):
            raise ValueError('priority must be RECEPTION or PREPARATION')
        iris.sql.exec('START TRANSACTION')
        try:
            query('UPDATE SC_Data.TDAGameRun SET GameID=GameID WHERE ID=?', run_id)
            runs = query('SELECT StartedEpoch,DurationSeconds,HourSeconds FROM SC_Data.TDAGameRun WHERE ID=?', run_id)
            if not runs:
                iris.sql.exec('ROLLBACK')
                return {'http_status': 404, 'error': 'Game run not found'}
            start, duration, speed = map(float, runs[0])
            now = time.time()
            simulated = datetime.fromtimestamp(start) + timedelta(hours=(now-start)/speed)
            if not start <= now <= start + duration or simulated.weekday() >= 5 or not day_time(6) <= simulated.time() < day_time(14):
                iris.sql.exec('ROLLBACK')
                return {'http_status': 409, 'error': 'Sam cannot issue an instruction now'}
            if not query('SELECT ID FROM SC_Data.TDATeamPriority WHERE RunID=? AND TeamCode=?', run_id, int(team_text)):
                iris.sql.exec('ROLLBACK')
                return {'http_status': 409, 'error': 'Legacy game has no team priorities'}
            if query("SELECT ID FROM SC_Data.TDAWarehouseTask WHERE RunID=? AND Status IN ('WAITING','ACTIVE')", run_id):
                spec = importlib.util.spec_from_file_location('tda_work_scheduler', '/opt/tda-python/TDA-WorkScheduler.py')
                scheduler = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(scheduler)
                settled = scheduler.advance_locked(run_id, simulated)
                if settled['http_status'] != 200 or settled.get('needsAttendance'):
                    iris.sql.exec('ROLLBACK')
                    return {'http_status': 409, 'error': 'Settle existing work and attendance before changing priority'}
            stamp = simulated.strftime('%Y-%m-%d %H:%M:%S')
            query('UPDATE SC_Data.TDATeamPriority SET Priority=?,EffectiveAt=CAST(? AS TIMESTAMP),UpdatedBy=? WHERE RunID=? AND TeamCode=?',
                  data['priority'], stamp, user, run_id, int(team_text))
            iris.sql.exec('COMMIT')
            return {'http_status': 200, 'runId': run_id, 'team': int(team_text), 'priority': data['priority'], 'effectiveAt': stamp}
        except Exception:
            iris.sql.exec('ROLLBACK')
            raise
    except (ValueError, KeyError, TypeError, OverflowError, json.JSONDecodeError) as exc:
        return {'http_status': 400, 'error': str(exc)}
