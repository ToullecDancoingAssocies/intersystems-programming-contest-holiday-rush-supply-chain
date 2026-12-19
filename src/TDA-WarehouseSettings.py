"""Read and update scenario parameters; coordinate updates with game snapshots."""
from decimal import Decimal, InvalidOperation
import json
import iris

DEFAULTS = (
    ('BASE_HOURLY_WAGE', '8', 'USD/hour', 'Hourly wage'),
    ('OVERTIME_PREMIUM', '.25', 'ratio', 'Overtime premium after eight hours'),
    ('PRODUCTIVITY_KG_PER_HOUR', '10', 'kg/hour', 'Productivity per employee'),
    ('PICKUP_TRIGGER_KG', '100', 'kg', 'Automatic pickup threshold'),
    ('PICKUP_CAPACITY_KG', '100', 'kg', 'Standard carrier capacity'),
    ('PICKUP_COST', '50', 'USD', 'Standard carrier visit'),
    ('OVERSIZED_PICKUP_COST', '75', 'USD', 'Oversized carrier visit'),
    ('INBOUND_DAMAGE_PROBABILITY', '.02', 'ratio', 'Inbound transport damage'),
    ('SUPPLIER_DELAY_SIGMA_HOURS', '24', 'hour', 'Provisional standard deviation of supplier arrival variation'),
    ('HUMIDITY_LOSS_PROBABILITY', '.01', 'ratio', 'Irrecoverable after inspection'),
    ('HUMIDITY_REPAIR_PROBABILITY', '.20', 'ratio', 'Repair after inspection'),
    ('STORAGE_USD_PER_KG_HOUR', '.0001', 'USD/kg/hour', 'Provisional storage rate; game calibration required'),
    ('ABSENCE_BASE_PROBABILITY', '.02', 'ratio', 'Provisional absence baseline; game calibration required'),
    ('ABSENCE_INCREASE_PER_OVERTIME_HOUR', '.002', 'ratio/hour', 'Provisional absence increase; game calibration required'),
)


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


def lock_configuration():
    """Lock the shared row until the calling transaction finishes."""
    if not query('SELECT SettingKey FROM SC_Data.TDAWarehouseSetting WHERE SettingKey=?', 'BASE_HOURLY_WAGE'):
        raise ValueError('Warehouse settings are not initialized')
    if not query('SELECT ID FROM SC_Data.TDAReservationControl WHERE ID=?', 'CONFIG'):
        raise ValueError('Configuration lock is not initialized')
    query('UPDATE SC_Data.TDAReservationControl SET Revision=Revision+1 WHERE ID=?', 'CONFIG')


def snapshot():
    """Call inside a transaction after lock_configuration()."""
    rows = query('SELECT SettingKey,SettingValue,Unit FROM SC_Data.TDAWarehouseSetting ORDER BY SettingKey')
    values = {str(key): {'value': None if value in (None, '') else str(value), 'unit': str(unit)}
              for key, value, unit in rows}
    if not {item[0] for item in DEFAULTS}.issubset(values):
        raise ValueError('Warehouse settings are incomplete')
    return {'version': 1, 'settings': values}


def initialize():
    """Insert missing defaults only; never overwrite existing settings."""
    iris.sql.exec('START TRANSACTION')
    try:
        if not query('SELECT ID FROM SC_Data.TDAReservationControl WHERE ID=?', 'CONFIG'):
            query('INSERT INTO SC_Data.TDAReservationControl (ID,Revision) VALUES (?,0)', 'CONFIG')
        for key, value, unit, description in DEFAULTS:
            if query('SELECT SettingKey FROM SC_Data.TDAWarehouseSetting WHERE SettingKey=?', key):
                continue
            if value is None:
                query('INSERT INTO SC_Data.TDAWarehouseSetting (SettingKey, SettingValue, Unit, Description) VALUES (?, NULL, ?, ?)', key, unit, description)
            else:
                query('INSERT INTO SC_Data.TDAWarehouseSetting (SettingKey, SettingValue, Unit, Description) VALUES (?, ?, ?, ?)', key, value, unit, description)
        iris.sql.exec('COMMIT')
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise


def read():
    rows = query('SELECT SettingKey, SettingValue, Unit, Description FROM SC_Data.TDAWarehouseSetting ORDER BY SettingKey')
    return {'http_status': 200, 'settings': [{'key': key, 'value': None if value in (None, '') else str(value), 'unit': unit, 'description': description} for key, value, unit, description in rows]}


def update(key, body):
    try:
        data = json.loads(body)
        if not isinstance(data, dict) or set(data) != {'value'} or isinstance(data['value'], bool):
            raise ValueError('Provide only a numeric value')
        value = Decimal(str(data['value']))
        if not value.is_finite() or value < 0 or value >= Decimal('1000000000000') or value.as_tuple().exponent < -6:
            raise ValueError('Value must be non-negative with at most six decimal places')
        iris.sql.exec('START TRANSACTION')
        try:
            lock_configuration()
            result = _update_locked(key, value)
            iris.sql.exec('COMMIT')
            return result
        except Exception:
            iris.sql.exec('ROLLBACK')
            raise
    except (ValueError, TypeError, InvalidOperation, json.JSONDecodeError) as exc:
        return {'http_status': 400, 'error': str(exc)}


def _update_locked(key, value):
    rows = query('SELECT Unit FROM SC_Data.TDAWarehouseSetting WHERE SettingKey=?', key)
    if not rows:
        return {'http_status': 404, 'error': 'Unknown setting'}
    if rows[0][0] in ('ratio', 'ratio/hour') and value > 1:
        raise ValueError('Probability or ratio must not exceed one')
    if key in ('PRODUCTIVITY_KG_PER_HOUR', 'PICKUP_TRIGGER_KG', 'PICKUP_CAPACITY_KG') and value == 0:
        raise ValueError('Value must be positive')
    if key in ('HUMIDITY_LOSS_PROBABILITY', 'HUMIDITY_REPAIR_PROBABILITY'):
        other = 'HUMIDITY_REPAIR_PROBABILITY' if key == 'HUMIDITY_LOSS_PROBABILITY' else 'HUMIDITY_LOSS_PROBABILITY'
        other_value = query('SELECT SettingValue FROM SC_Data.TDAWarehouseSetting WHERE SettingKey=?', other)[0][0]
        if other_value in (None, '') or value + Decimal(str(other_value)) > 1:
            raise ValueError('Humidity probabilities cannot exceed one in total')
    query('UPDATE SC_Data.TDAWarehouseSetting SET SettingValue=? WHERE SettingKey=?', str(value), key)
    return {'http_status': 200, 'key': key, 'value': str(value)}
