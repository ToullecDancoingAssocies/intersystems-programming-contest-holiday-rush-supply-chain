import csv
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / 'data'
def read(name):
    with (DATA / name).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))
def add(name, rows):
    if not rows:
        return
    current = read(name)
    if any(r['ID'].startswith('SYN-COV-') for r in current if 'ID' in r):
        raise ValueError(f'Synthetic coverage already exists in {name}')
    with (DATA / name).open('a', encoding='utf-8', newline='') as f:
        csv.writer(f).writerows(rows)

products = read('products.csv')
parts = [r['ID'] for r in products if r['Type'] == 'Part']
finished = [r['ID'] for r in products if r['Type'] == 'Product']
suppliers = [r['ID'] for r in read('suppliers.csv')]
customers = read('customers.csv')
carriers = ['CAR-HERMES','CAR-PEGASUS','CAR-PHEIDIPPIDES','CAR-GABRIEL','CAR-HORS']
purchase_orders, purchase_lines, sales_orders, sales_lines = [], [], [], []
shipments, shipment_lines = [], []
for i in range(10):
    po = f'SYN-COV-PO-{i+1:02}'
    so = f'SYN-COV-SO-{i+1:02}'
    cust = customers[i % len(customers)]
    purchase_orders.append([po,suppliers[i % len(suppliers)],'Open','2026-12-05','LOC-WARE-001',len(parts)*100,'USD','2026-12-17','2026-12-21'])
    for j, item in enumerate(parts, 1):
        line = j * 10
        purchase_lines.append([f'{po}-{line}',po,line,item,10,'Each','Active',100,'USD'])
    sales_orders.append([so,cust['ID'],'Open','Sales','2026-12-05',cust['PrimaryLocation'],len(finished)*100,'USD','2026-12-15','2026-12-19','2026-12-15','2026-12-19'])
    for j, product in enumerate(finished, 1):
        line = j * 10
        sales_lines.append([f'{so}-{line}',so,line,product,2,'Each','Active',100,'USD'])
    for j, carrier in enumerate(carriers):
        ship = f'SYN-COV-SHIP-{i+1:02}-{j+1}'
        line = (j + 1) * 10
        shipments.append([ship,cust['ID'],'Shipped',carrier,'LOC-WARE-001',cust['PrimaryLocation'],'2026-12-10 09:00:00','2026-12-14 09:00:00','','2026-12-19 09:00:00','2026-12-19 09:00:00','Truck',''])
        shipment_lines.append([ship+'-10',ship,10,f'{so}-{line}',so,line,finished[j],1,'Each'])

add('purchaseOrders.csv', purchase_orders)
add('purchaseOrderLines.csv', purchase_lines)
add('salesOrders.csv', sales_orders)
add('salesOrderLines.csv', sales_lines)
add('salesShipments.csv', shipments)
add('salesShipmentLines.csv', shipment_lines)
