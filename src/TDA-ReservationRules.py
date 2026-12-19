"""Compute remaining sold quantities before expanding product BOMs."""
from decimal import Decimal, InvalidOperation


def outstanding_lines(order_lines, shipped_lines, include_ids=False):
    """Return undelivered sales lines, including pre-existing SCO orders.

    `shipped_lines` must contain only quantities actually handed to the carrier.
    The caller determines eligible order and shipment statuses from SCO.
    """
    def quantity(value):
        try:
            value = Decimal(str(value))
        except (InvalidOperation, ValueError):
            raise ValueError('Invalid quantity')
        if not value.is_finite() or value < 0:
            raise ValueError('Invalid quantity')
        return value

    delivered = {}
    for shipment in shipped_lines:
        line_id = shipment['salesOrderLineId']
        delivered[line_id] = delivered.get(line_id, Decimal(0)) + quantity(shipment['quantity'])

    result = []
    seen = set()
    for line in order_lines:
        line_id = line['id']
        if not line_id or line_id in seen:
            raise ValueError('Duplicate or missing order line ID')
        seen.add(line_id)
        ordered = quantity(line['quantity'])
        sent = delivered.get(line_id, Decimal(0))
        if sent > ordered:
            raise ValueError('Delivered quantity exceeds ordered quantity for ' + str(line_id))
        if ordered > sent:
            item = {'productId': line['productId'], 'quantity': str(ordered - sent)}
            if include_ids:
                item['id'] = line_id
            result.append(item)
    return result
