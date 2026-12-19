"""Persisted alerts; a poll marks returned alerts communicated without deletion."""
import json
import uuid
import iris


def query(sql, *args):
    try:
        return list(iris.sql.prepare(sql).execute(*args))
    except Exception as exc:
        if getattr(exc, 'sqlcode', None) == 100:
            return []
        raise


def poll(alert_type='', product_id=''):
    batch = uuid.uuid4().hex
    iris.sql.exec('START TRANSACTION')
    try:
        sql = 'UPDATE SC_Data.TDAAlert SET CommunicatedAt=CURRENT_TIMESTAMP, CommunicationBatch=? WHERE CommunicatedAt IS NULL'
        parameters = [batch]
        if alert_type:
            sql += ' AND AlertType=?'
            parameters.append(alert_type)
        if product_id:
            sql += ' AND ProductID=?'
            parameters.append(product_id)
        query(sql, *parameters)
        rows = query('SELECT ID, AlertType, ProductID, Message, CAST(CreatedAt AS VARCHAR(32)), CAST(CommunicatedAt AS VARCHAR(32)) FROM SC_Data.TDAAlert WHERE CommunicationBatch=? ORDER BY CreatedAt, ID', batch)
        alerts = [{'id': row[0], 'type': row[1], 'productId': row[2], 'message': row[3],
                   'createdAt': str(row[4]), 'communicatedAt': str(row[5])} for row in rows]
        iris.sql.exec('COMMIT')
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise
    return json.dumps({'http_status': 200, 'alerts': alerts})
