"""Expand a customer's sales shortcuts into the physical products to prepare."""
from decimal import Decimal, InvalidOperation


def required_items(lines, bom_for_product):
    """Return product quantities; alternate BOM entries are not extra requirements.

    bom_for_product returns (item_id, quantity, unit, is_alternate) rows.
    Nested BOMs are expanded recursively. Cycles are rejected.
    """
    totals = {}
    units = {}
    def expand(product, ordered, unit, ancestors):
        if product in ancestors:
            raise ValueError('Cyclic BOM for ' + product)
        rows = list(bom_for_product(product))
        components = [row for row in rows if not row[3]]
        if rows and not components:
            raise ValueError('No primary components in BOM for ' + product)
        if not components:
            normalized_unit = str(unit).upper()
            if product in units and units[product] != normalized_unit:
                raise ValueError('Incompatible units for ' + product)
            units[product] = normalized_unit
            totals[product] = totals.get(product, Decimal(0)) + ordered
            return
        for item, amount, component_unit, _ in components:
            if not item or not component_unit or amount is None:
                raise ValueError('Incomplete BOM for ' + product)
            try:
                amount = Decimal(str(amount))
            except (InvalidOperation, ValueError):
                raise ValueError('Invalid BOM quantity for ' + product)
            if not amount.is_finite() or amount <= 0:
                raise ValueError('Invalid BOM quantity for ' + product)
            expand(item, ordered * amount, component_unit, ancestors | {product})

    for line in lines:
        try:
            ordered = Decimal(str(line['quantity']))
        except (InvalidOperation, ValueError):
            raise ValueError('Invalid order quantity')
        if not ordered.is_finite() or ordered <= 0:
            raise ValueError('Invalid order quantity')
        expand(line['productId'], ordered, 'Each', set())
    return [{'productId': item, 'quantity': str(totals[item]), 'unit': units[item]}
            for item in sorted(totals)]
