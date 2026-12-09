"""Sam's forecast decisions; persisting a forecast never changes stock."""
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
import json
import uuid
import iris


def create(body, username):
    try:
        data = json.loads(body)
        if not isinstance(data, dict) or not isinstance(data.get('lines'), list) or not 1 <= len(data['lines']) <= 100:
            raise ValueError('lines must contain 1 to 100 forecast lines')
        notes = data.get('notes', '')
        if not isinstance(notes, str) or len(notes) > 1000:
            raise ValueError('notes must be a string of at most 1000 characters')
        lines = []
        for line in data['lines']:
            if not isinstance(line, dict):
                raise ValueError('each line must be an object')
            product = line.get('productId')
            unit = line.get('unit')
            if not isinstance(product, str) or not product or len(product) > 256 or not isinstance(unit, str) or not unit or len(unit) > 32:
                raise ValueError('productId and unit are required')
            value = Decimal(str(line.get('quantity')))
            if not value.is_finite() or value <= 0 or value >= Decimal('1000000000000000') or value.as_tuple().exponent < -3:
                raise ValueError('quantity must be positive with at most three decimal places')
            needed = date.fromisoformat(line.get('neededBy', '')).isoformat()
            if not list(iris.sql.prepare('SELECT uid FROM SC_Data.Product WHERE uid=?').execute(product)):
                raise ValueError('unknown product: ' + product)
            lines.append((product, str(value), unit, needed))
    except (ValueError, TypeError, InvalidOperation) as exc:
        return json.dumps({'http_status': 400, 'error': str(exc)})
    forecast_id = uuid.uuid4().hex
    iris.sql.exec('START TRANSACTION')
    try:
        iris.sql.prepare('INSERT INTO SC_Data.TDAForecastDecision (ID, CreatedAt, CreatedBy, Notes) VALUES (?, CURRENT_TIMESTAMP, ?, ?)').execute(forecast_id, username, notes)
        statement = iris.sql.prepare('INSERT INTO SC_Data.TDAForecastLine (ID, ForecastID, ProductID, Quantity, UoM, NeededBy) VALUES (?, ?, ?, ?, ?, CAST(? AS DATE))')
        for product, quantity, unit, needed in lines:
            statement.execute(uuid.uuid4().hex, forecast_id, product, quantity, unit, needed)
        iris.sql.exec('COMMIT')
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise
    return json.dumps({'http_status': 201, 'forecastId': forecast_id, 'lineCount': len(lines)})


def get(forecast_id):
    if not isinstance(forecast_id, str) or len(forecast_id) > 64:
        return json.dumps({'http_status': 400, 'error': 'Invalid forecast ID'})
    header = list(iris.sql.prepare('SELECT %EXTERNAL(CreatedAt), CreatedBy, Notes FROM SC_Data.TDAForecastDecision WHERE ID=?').execute(forecast_id))
    if not header:
        return json.dumps({'http_status': 404, 'error': 'Forecast not found'})
    rows = iris.sql.prepare('SELECT ID, ProductID, Quantity, UoM, NeededBy FROM SC_Data.TDAForecastLine WHERE ForecastID=? ORDER BY ID').execute(forecast_id)
    return json.dumps({'http_status': 200, 'forecastId': forecast_id, 'createdAt': str(header[0][0]), 'createdBy': header[0][1], 'notes': header[0][2],
                       'lines': [{'id': row[0], 'productId': row[1], 'quantity': str(row[2]), 'unit': row[3], 'neededBy': (date(1840, 12, 31) + timedelta(days=int(row[4]))).isoformat()} for row in rows]})


def list_forecasts():
    rows = iris.sql.exec('SELECT TOP 100 ID, %EXTERNAL(CreatedAt), CreatedBy, Notes FROM SC_Data.TDAForecastDecision ORDER BY CreatedAt DESC, ID')
    return json.dumps({'http_status': 200, 'limit': 100, 'forecasts': [
        {'forecastId': row[0], 'createdAt': str(row[1]), 'createdBy': row[2], 'notes': row[3]} for row in rows]})
