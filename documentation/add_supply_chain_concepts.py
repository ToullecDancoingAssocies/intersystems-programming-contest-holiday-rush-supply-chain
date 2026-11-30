import csv
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / 'data'

def read(name):
    with (DATA / name).open(encoding='utf-8-sig', newline='') as file:
        return list(csv.DictReader(file))

def write(name, fields, rows):
    path = DATA / name
    if path.exists():
        raise FileExistsError(f'Refusing to overwrite {path}')
    with path.open('x', encoding='utf-8', newline='') as file:
        writer = csv.writer(file)
        writer.writerow(fields)
        writer.writerows(rows)

files = ['humidityReadings.csv','humidityPolicies.csv','productSupplier.csv',
         'stockReservations.csv','componentSubstitutions.csv','inventoryLosses.csv',
         'shippingCosts.csv','preparationCapacity.csv']
if any((DATA / name).exists() for name in files):
    raise FileExistsError('A destination file already exists; no file was written.')

products = {r['ID']: r for r in read('products.csv')}
suppliers = {r['ID']: r for r in read('suppliers.csv')}
purchase_orders = {r['ID']: r for r in read('purchaseOrders.csv')}
sales_orders = {r['ID']: r for r in read('salesOrders.csv')}
inventory = read('productInventory.csv')
warehouse = 'LOC-WARE-001'

start = datetime(2026, 12, 4, 21)
readings = [[f'HUM-{i:03}', warehouse, (start + timedelta(hours=12*i)).strftime('%Y-%m-%d %H:%M:%S'),
             value, 'Percent', 'Synthetic']
            for i, value in enumerate([55,57,61,64,68,72,76,79,74,69,66,71,77], 1)]
write('humidityReadings.csv', ['ID','LocationId','ObservedAt','RelativeHumidity','UoM','Source'], readings)
write('humidityPolicies.csv', ['ID','LocationId','WarningPercent','CriticalPercent'],
      [['HUM-POL-WARE', warehouse, 70, 80]])

counts = Counter()
for line in read('purchaseOrderLines.csv'):
    order = purchase_orders.get(line['OrderId'])
    if order and line['ProductId'] in products and order['SupplierId'] in suppliers:
        counts[(line['ProductId'], order['SupplierId'])] += 1
pairs = sorted(counts)
product_suppliers = [[f'PS-{i:04}', product, supplier, 3 + (i % 10), 'Days', count, 'Synthetic estimate']
                     for i, ((product, supplier), count) in enumerate(sorted(counts.items()), 1)]
write('productSupplier.csv', ['ID','ProductId','SupplierId','LeadTime','LeadTimeUoM','ObservedOrderLineCount','LeadTimeSource'], product_suppliers)

stock = defaultdict(float)
for row in inventory:
    if row['LocationId'] == warehouse and row['UoM'].lower() == 'each':
        stock[row['ProductId']] += float(row['Quantity'] or 0)
shipped = defaultdict(float)
for row in read('salesShipmentLines.csv'):
    shipped[row['OrderLineId']] += float(row['Quantity'] or 0)
reservations = []
for line in read('salesOrderLines.csv'):
    order = sales_orders.get(line['OrderId'])
    if not order or order['Status'].lower() != 'open' or not line['OrderId'].startswith('SYN-FULL-'):
        continue
    product = line['ProductId']
    outstanding = max(0, float(line['Quantity'] or 0) - shipped[line['ID']])
    reserved = min(outstanding, stock[product], 4)
    if reserved > 0:
        reservations.append([f'RES-{len(reservations)+1:04}',line['OrderId'],line['ID'],product,warehouse,int(reserved),'Each','2026-12-11 12:00:00','Active'])
        stock[product] -= reserved
write('stockReservations.csv', ['ID','SalesOrderId','SalesOrderLineId','ProductId','LocationId','Quantity','UoM','ReservedAt','Status'], reservations)

pairs = [('PROD-XMAS','PART-FIR','PART-SPRUCE'),('PROD-XMAS','PART-LIGHTS','PART-LED'),
         ('PROD-CHEESE','PART-BRIE','PART-CHEESEALT'),('PROD-CHEESE','PART-WINE','PART-BURG'),
         ('PROD-GOURMET','PART-DELI','PART-DELIPEC'),('PROD-GOURMET','PART-DELI','PART-DELICOM'),
         ('PROD-GOURMET','PART-DELI','PART-DELIBEA')]
write('componentSubstitutions.csv',['ID','ProductId','OriginalItemId','SubstituteItemId','OriginalQuantity','SubstituteQuantity','UoM'],
      [[f'SUB-{i:03}',p,original,sub,1,1,'Each'] for i,(p,original,sub) in enumerate(pairs,1)])

losses = []
for row in inventory:
    product = products.get(row['ProductId'], {})
    if row['LocationId'] == warehouse and product.get('Family') == 'Food' and float(row['Quantity'] or 0) > 1 and row['ExpirationDate']:
        losses.append([f'LOSS-{len(losses)+1:03}',row['id'],row['ProductId'],warehouse,1,'Each','2026-12-10 15:00:00','Damaged packaging'])
        if len(losses) == 5:
            break
write('inventoryLosses.csv',['ID','InventoryRecordId','ProductId','LocationId','Quantity','UoM','OccurredAt','Reason'],losses)

costs = []
for kind, filename in [('Supply','supplyShipments.csv'),('Sales','salesShipments.csv')]:
    for row in read(filename):
        if not row['ID'].startswith('SYN-FULL-'):
            continue
        amount = 12 + (len(costs) * 7 % 49)
        costs.append([f'COST-{len(costs)+1:04}',kind,row['ID'],row['CarrierID'],amount,'USD','Synthetic estimate'])
write('shippingCosts.csv',['ID','ShipmentType','ShipmentId','CarrierId','Amount','Currency','Source'],costs)

capacity = []
for day in range(52):
    current = datetime(2026,12,11) + timedelta(days=day)
    capacity.append([f'CAP-{day+1:03}',warehouse,current.strftime('%Y-%m-%d'),
                     0 if current.weekday()==6 else (80 if current.weekday()==5 else 140),'Assortment','Synthetic'])
write('preparationCapacity.csv',['ID','LocationId','Date','MaxAssortments','UoM','Source'],capacity)
