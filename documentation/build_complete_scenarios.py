import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / 'data'
randomizer = random.Random(20261211)
snapshot = datetime(2026, 12, 11)
def read(name):
    with (DATA / name).open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        return reader.fieldnames, list(reader)
def write(name, fields, rows):
    with (DATA / name).open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
def date(d): return d.strftime('%Y-%m-%d')
def stamp(d): return d.strftime('%Y-%m-%d 09:00:00')
def add(name, values):
    fields, rows = tables[name]
    rows.append(dict(zip(fields, map(str, values))))

names = ['purchaseOrders.csv','purchaseOrderLines.csv','supplyShipments.csv','supplyShipmentLines.csv','salesOrders.csv','salesOrderLines.csv','salesShipments.csv','salesShipmentLines.csv','productInventory.csv','inventoryThresholds.csv','demandPlan.csv']
tables = {n: read(n) for n in names}
# Replace only the earlier coverage-only examples and earlier runs of this generator.
for fields, rows in tables.values():
    rows[:] = [r for r in rows if not any(str(v).startswith(('SYN-COV-', 'SYN-FULL-')) for v in r.values() if v)]
_, products = read('products.csv')
_, suppliers = read('suppliers.csv')
_, customers = read('customers.csv')
_, carriers = read('carriers.csv')
parts = [r for r in products if r['Type'] == 'Part']
finished = [r for r in products if r['Type'] == 'Product']
warehouse = 'LOC-WARE-001'

for index, part in enumerate(parts):
    product = part['ID']
    # Prefer contextually sensible suppliers for the new assortments.
    if part['Family'] == 'Western': supplier = next(x for x in suppliers if x['ID'] == 'ARSENAL')
    elif part['Family'] == 'Equestrian': supplier = next(x for x in suppliers if x['ID'] == 'BHV')
    else: supplier = suppliers[index % len(suppliers)]
    existing_stock = any(r['ProductId'] == product and r['LocationId'] == warehouse for r in tables['productInventory.csv'][1])
    if not existing_stock:
        for lot in range(2):
            expiry = stamp(datetime(2027, 1, 4) + timedelta(days=(index * 19 + lot * 65) % 540)) if part['Family'] == 'Food' else ''
            add('productInventory.csv', [f'SYN-FULL-LOT-{index:03}-{lot}',warehouse,product,randomizer.randint(8,55),'Each',expiry])
    if not any(r['ProductId'] == product and r['LocationId'] == warehouse for r in tables['inventoryThresholds.csv'][1]):
        low = randomizer.randint(8,25)
        add('inventoryThresholds.csv',[f'SYN-FULL-TH-{index:03}',warehouse,product,low*4,low])
    for k in range(10):
        placed = datetime(2026,11,20) + timedelta(days=(index*3+k*2)%21)
        requested = placed + timedelta(days=5+(k%6))
        shipped = placed + timedelta(days=2+(k%4))
        delivered = shipped + timedelta(days=2+(k%5))
        quantity = 12 + (index*7+k*11)%80
        value = quantity * (8 + index%17)
        oid = f'SYN-FULL-PO-{index:03}-{k:02}'
        received = delivered <= snapshot
        add('purchaseOrders.csv',[oid,supplier['ID'],'Closed' if received else 'Open',date(placed),warehouse,value,'USD',date(shipped),date(requested)])
        add('purchaseOrderLines.csv',[oid+'-10',oid,10,product,quantity,'Each','Active',value,'USD'])
        if shipped <= snapshot:
            sid = f'SYN-FULL-IN-{index:03}-{k:02}'
            carrier = carriers[(index+k)%len(carriers)]['ID']
            add('supplyShipments.csv',[sid,supplier['ID'],'Delivered' if received else 'Shipped',carrier,supplier['PrimaryLocation'],warehouse,stamp(shipped),stamp(delivered),stamp(delivered) if received else '',stamp(requested),stamp(requested),'Truck',''])
            add('supplyShipmentLines.csv',[sid+'-10',sid,10,oid+'-10',oid,10,product,quantity,'Each'])

for index, product in enumerate(finished):
    pid = product['ID']
    if not any(r['ProductId'] == pid and r['LocationId'] == warehouse for r in tables['inventoryThresholds.csv'][1]):
        add('inventoryThresholds.csv',[f'SYN-FULL-TH-P-{index:03}',warehouse,pid,120,25])
    if not any(r['ProductId'] == pid and r['LocationId'] == warehouse for r in tables['productInventory.csv'][1]):
        add('productInventory.csv',[f'SYN-FULL-ST-P-{index:03}',warehouse,pid,randomizer.randint(20,55),'Each',''])
    for week in range(8):
        start = datetime(2026,12,7)+timedelta(days=week*7)
        if not any(r['Product']==pid and r['Location']==warehouse and r['StartDate'].startswith(date(start)) for r in tables['demandPlan.csv'][1]):
            add('demandPlan.csv',[f'SYN-FULL-DEM-{index:03}-{week}',pid,warehouse,stamp(start),7,randomizer.randint(20,100),'Each'])
    for k in range(10):
        customer = customers[(index+k)%len(customers)]
        placed = datetime(2026,11,20)+timedelta(days=(index*2+k*2)%21)
        requested = placed+timedelta(days=5+k%7)
        shipped = placed+timedelta(days=2+k%4)
        delivered = shipped+timedelta(days=2+k%5)
        quantity = 2+(index*3+k*5)%18
        amount = quantity*(45+index*7)
        oid = f'SYN-FULL-SO-{index:03}-{k:02}'
        received = delivered <= snapshot
        add('salesOrders.csv',[oid,customer['ID'],'Closed' if received else 'Open','Sales',date(placed),customer['PrimaryLocation'],amount,'USD',date(shipped),date(requested),date(shipped),date(requested)])
        add('salesOrderLines.csv',[oid+'-10',oid,10,pid,quantity,'Each','Active',amount,'USD'])
        if shipped <= snapshot:
            sid = f'SYN-FULL-OUT-{index:03}-{k:02}'
            carrier = carriers[(index+k)%len(carriers)]['ID']
            add('salesShipments.csv',[sid,customer['ID'],'Delivered' if received else 'Shipped',carrier,warehouse,customer['PrimaryLocation'],stamp(shipped),stamp(delivered),stamp(delivered) if received else '',stamp(requested),stamp(requested),'Truck',''])
            add('salesShipmentLines.csv',[sid+'-10',sid,10,oid+'-10',oid,10,pid,quantity,'Each'])

for name, (fields, rows) in tables.items(): write(name, fields, rows)
