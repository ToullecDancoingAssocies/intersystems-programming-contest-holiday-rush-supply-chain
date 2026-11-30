import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / 'data'
OUT = ROOT / 'documentation' / 'DATA-STRUCTURE.PDF'

# Les associations sont déduites des noms des colonnes, sans contrainte SQL fournie.
relations = [
    ('suppliers', 'purchaseOrders', 'ID -> SupplierId', '1,N'),
    ('customers', 'salesOrders', 'ID -> CustomerId', '1,N'),
    ('purchaseOrders', 'purchaseOrderLines', 'ID -> OrderId', '1,N'),
    ('salesOrders', 'salesOrderLines', 'ID -> OrderId', '1,N'),
    ('supplyShipments', 'supplyShipmentLines', 'ID -> ShipmentId', '1,N'),
    ('salesShipments', 'salesShipmentLines', 'ID -> ShipmentId', '1,N'),
    ('purchaseOrderLines', 'supplyShipmentLines', 'ID -> OrderLineId', '1,N'),
    ('salesOrderLines', 'salesShipmentLines', 'ID -> OrderLineId', '1,N'),
    ('suppliers', 'supplyShipments', 'ID -> SupplierId', '1,N'),
    ('customers', 'salesShipments', 'ID -> CustomerId', '1,N'),
    ('carriers', 'supplyShipments / salesShipments', 'ID -> CarrierID', '1,N'),
    ('products', 'order lines / shipment lines', 'ID -> ProductId', '1,N'),
    ('products', 'productInventory / inventoryThresholds', 'ID -> ProductId', '1,N'),
    ('locations', 'productInventory / inventoryThresholds', 'ID -> LocationId', '1,N'),
    ('locations', 'shipments', 'ID -> OriginId / DestinationId', '1,N'),
    ('products', 'BOM', 'ID -> ProductId / ItemId / Parent Item Id', '1,N'),
    ('products / locations', 'demandPlan', 'ID -> Product / Location', '1,N'),
    ('locations', 'suppliers / customers', 'ID -> PrimaryLocation', '1,N'),
    ('locations', 'purchaseOrders / salesOrders', 'ID -> ShipTo', '1,N'),
]

def esc(s):
    return str(s).replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')

pages = []
def page(title, lines):
    commands = ['BT /F1 15 Tf 42 800 Td (' + esc(title) + ') Tj ET']
    y = 775
    for line in lines:
        commands.append('BT /F1 9 Tf 42 %s Td (%s) Tj ET' % (y, esc(line)))
        y -= 15
    pages.append('\n'.join(commands).encode('cp1252', errors='replace'))

page('Conceptual data model - Flow overview', [
    'SUPPLIER  1 ---- N  PURCHASE ORDER  1 ---- N  PURCHASE ORDER LINE',
    '       |                                                  |',
    '       1                                                  1',
    '       |                                                  |',
    '       N                                                  N',
    'SUPPLY SHIPMENT  1 ---- N  SUPPLY SHIPMENT LINE',
    '',
    'CUSTOMER  1 ---- N  SALES ORDER  1 ---- N  SALES ORDER LINE',
    '    |                                              |',
    '    1                                              1',
    '    |                                              |',
    '    N                                              N',
    'SALES SHIPMENT  1 ---- N  SALES SHIPMENT LINE',
    '',
    'PRODUCT  1 ---- N  INVENTORY  N ---- 1  LOCATION',
    'PRODUCT  1 ---- N  INVENTORY THRESHOLD  N ---- 1  LOCATION',
    'PRODUCT  1 ---- N  DEMAND PLAN  N ---- 1  LOCATION',
    'PRODUCT  1 ---- N  BILL OF MATERIALS  N ---- 1  COMPONENT PRODUCT',
    '',
    'Cardinalities show inferred reference direction; minimum cardinalities and',
    'constraints are not guaranteed by the CSV files. See the detailed associations.',
    'Source: CrunchCo contest dataset, snapshot of December 11, 2026.',
])
for i in range(0, len(relations), 9):
    lines = []
    for left, right, key, card in relations[i:i+9]:
        lines += [f'{left}  {card}  {right}', f'    Reference: {key}']
    page('Conceptual data model - Inferred associations (%s)' % (i // 9 + 1), lines)

files = sorted(DATA.glob('*.csv'), key=lambda p: p.name.lower())
for start in range(0, len(files), 3):
    lines = []
    for path in files[start:start+3]:
        with path.open(encoding='utf-8-sig', newline='') as f:
            reader = csv.reader(f)
            headers = next(reader)
            count = sum(1 for _ in reader)
        lines.append(f'{path.stem}  ({count} records)')
        for header in headers:
            lines.append('    ' + header)
        lines.append('')
    page('Concept and property dictionary (%s)' % (start // 3 + 1), lines)

objects = []
def add(data):
    objects.append(data)
    return len(objects)
catalog = add(b'')
pages_id = add(b'')
font = add(b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>')
page_ids = []
for content in pages:
    stream = add(b'<< /Length %d >>\nstream\n' % len(content) + content + b'\nendstream')
    page_ids.append(add(f'<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 {font} 0 R >> >> /Contents {stream} 0 R >>'.encode()))
objects[catalog-1] = f'<< /Type /Catalog /Pages {pages_id} 0 R >>'.encode()
objects[pages_id-1] = ('<< /Type /Pages /Count %d /Kids [%s] >>' % (len(page_ids), ' '.join(f'{n} 0 R' for n in page_ids))).encode()
pdf = bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n')
offsets = [0]
for n, obj in enumerate(objects, 1):
    offsets.append(len(pdf))
    pdf.extend(f'{n} 0 obj\n'.encode() + obj + b'\nendobj\n')
xref = len(pdf)
pdf.extend(f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode())
for offset in offsets[1:]:
    pdf.extend(f'{offset:010} 00000 n \n'.encode())
pdf.extend(f'trailer\n<< /Size {len(offsets)} /Root {catalog} 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode())
OUT.write_bytes(pdf)
