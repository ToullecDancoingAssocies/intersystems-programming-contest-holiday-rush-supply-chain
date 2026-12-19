"""Capture supplier receipt inspections without making goods available."""
from decimal import Decimal, InvalidOperation
import json
import uuid
import iris


def _exists(table, column, value):
    return bool(list(iris.sql.prepare('SELECT ' + column + ' FROM SC_Data.' + table + ' WHERE ' + column + '=?').execute(value)))


def create(body, username):
    try:
        data = json.loads(body)
        if not isinstance(data, dict):
            raise ValueError('JSON object required')
        supplier = data.get('supplierId')
        shipment = data.get('shipmentId')
        if not isinstance(supplier, str) or not supplier or len(supplier) > 256 or not _exists('Supplier', 'uid', supplier):
            raise ValueError('unknown supplierId')
        if shipment is not None and (not isinstance(shipment, str) or len(shipment) > 256 or not _exists('SupplyShipment', 'uid', shipment)):
            raise ValueError('unknown shipmentId')
        if shipment is not None:
            matches = list(iris.sql.prepare('SELECT uid FROM SC_Data.SupplyShipment WHERE uid=? AND supplierId=?').execute(shipment, supplier))
            if not matches:
                raise ValueError('shipment does not belong to supplier')
        if not isinstance(data.get('lines'), list) or not 1 <= len(data['lines']) <= 100:
            raise ValueError('lines must contain 1 to 100 receipt lines')
        lines = []
        for line in data['lines']:
            if not isinstance(line, dict):
                raise ValueError('each line must be an object')
            product, unit = line.get('productId'), line.get('unit')
            condition, reason, lot = line.get('condition'), line.get('reason'), line.get('lotNumber')
            shipment_line = line.get('shipmentLineId')
            if not isinstance(product, str) or not product or len(product) > 256 or not _exists('Product', 'uid', product):
                raise ValueError('unknown productId')
            if not isinstance(unit, str) or not unit or len(unit) > 32 or not _exists('UnitOfMeasure', 'Code', unit):
                raise ValueError('unknown unit')
            if not isinstance(condition, str) or len(condition) > 32 or not _exists('TDAItemCondition', 'Code', condition):
                raise ValueError('unknown condition')
            if reason is not None and (not isinstance(reason, str) or len(reason) > 32 or not _exists('TDAReceiptReason', 'Code', reason)):
                raise ValueError('unknown reason')
            if lot is not None and (not isinstance(lot, str) or len(lot) > 256):
                raise ValueError('invalid lotNumber')
            if shipment_line is not None:
                if not shipment or not isinstance(shipment_line, str) or not shipment_line or len(shipment_line) > 256:
                    raise ValueError('shipmentLineId requires a valid shipmentId')
                matching = list(iris.sql.prepare('SELECT productId,unitOfMeasure FROM SC_Data.SupplyShipmentLine WHERE uid=? AND supplyShipmentId=?').execute(shipment_line, shipment))
                if not matching or matching[0][0] != product or str(matching[0][1] or '').upper() != unit.upper():
                    raise ValueError('shipment line, product or unit does not match the receipt')
            quantities = [Decimal(str(line.get(name))) for name in ('expected', 'counted', 'accepted', 'rejected')]
            if any(not q.is_finite() or q < 0 or q >= Decimal('1000000000000000') or q.as_tuple().exponent < -3 for q in quantities):
                raise ValueError('quantities must be non-negative with at most three decimal places')
            expected, counted, accepted, rejected = quantities
            if accepted + rejected != counted:
                raise ValueError('accepted plus rejected must equal counted')
            if (counted != expected or rejected > 0) and reason is None:
                raise ValueError('reason is required for a discrepancy or rejected items')
            lines.append((product, lot, *(str(q) for q in quantities), unit, condition, reason, shipment_line))
    except (ValueError, TypeError, InvalidOperation) as exc:
        return json.dumps({'http_status': 400, 'error': str(exc)})
    receipt_id = uuid.uuid4().hex
    iris.sql.exec('START TRANSACTION')
    try:
        if shipment is None:
            iris.sql.prepare('INSERT INTO SC_Data.TDAGoodsReceipt (ID, SupplierID, ShipmentID, ReceivedAt, OperatorID, StatusCode) VALUES (?, ?, NULL, CURRENT_TIMESTAMP, ?, ?)').execute(receipt_id, supplier, username, 'PENDING')
        else:
            iris.sql.prepare('INSERT INTO SC_Data.TDAGoodsReceipt (ID, SupplierID, ShipmentID, ReceivedAt, OperatorID, StatusCode) VALUES (?, ?, ?, CURRENT_TIMESTAMP, ?, ?)').execute(receipt_id, supplier, shipment, username, 'PENDING')
        for line in lines:
            values = (uuid.uuid4().hex, receipt_id, *line)
            placeholders = ', '.join('NULL' if value is None else '?' for value in values)
            statement = iris.sql.prepare('INSERT INTO SC_Data.TDAGoodsReceiptLine (ID, ReceiptID, ProductID, LotNumber, ExpectedQuantity, CountedQuantity, AcceptedQuantity, RejectedQuantity, UoM, ConditionCode, ReasonCode, ShipmentLineID) VALUES (' + placeholders + ')')
            statement.execute(*(value for value in values if value is not None))
        iris.sql.exec('COMMIT')
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise
    return json.dumps({'http_status': 201, 'receiptId': receipt_id, 'status': 'PENDING', 'lineCount': len(lines), 'availableForStock': False})


def get(receipt_id):
    if not isinstance(receipt_id, str) or len(receipt_id) > 64:
        return json.dumps({'http_status': 400, 'error': 'Invalid receipt ID'})
    rows = list(iris.sql.prepare('SELECT SupplierID, ShipmentID, %EXTERNAL(ReceivedAt), OperatorID, StatusCode FROM SC_Data.TDAGoodsReceipt WHERE ID=?').execute(receipt_id))
    if not rows:
        return json.dumps({'http_status': 404, 'error': 'Receipt not found'})
    header = rows[0]
    lines = iris.sql.prepare('SELECT ID, ProductID, LotNumber, ExpectedQuantity, CountedQuantity, AcceptedQuantity, RejectedQuantity, UoM, ConditionCode, ReasonCode, ShipmentLineID FROM SC_Data.TDAGoodsReceiptLine WHERE ReceiptID=? ORDER BY ID').execute(receipt_id)
    return json.dumps({'http_status': 200, 'receiptId': receipt_id, 'supplierId': header[0], 'shipmentId': header[1], 'receivedAt': str(header[2]), 'operator': header[3], 'status': header[4], 'availableForStock': False,
                       'lines': [{'id': row[0], 'productId': row[1], 'lotNumber': row[2], 'expected': str(row[3]), 'counted': str(row[4]), 'accepted': str(row[5]), 'rejected': str(row[6]), 'unit': row[7], 'condition': row[8], 'reason': row[9], 'shipmentLineId': row[10]} for row in lines]})


def list_receipts():
    rows = iris.sql.exec('SELECT TOP 100 ID, SupplierID, %EXTERNAL(ReceivedAt), OperatorID, StatusCode FROM SC_Data.TDAGoodsReceipt ORDER BY ReceivedAt DESC, ID')
    return json.dumps({'http_status': 200, 'limit': 100, 'receipts': [{'receiptId': row[0], 'supplierId': row[1], 'receivedAt': str(row[2]), 'operator': row[3], 'status': row[4]} for row in rows]})
