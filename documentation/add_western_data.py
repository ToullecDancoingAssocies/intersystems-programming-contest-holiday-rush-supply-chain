import csv
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / 'data'

def append(filename, rows):
    path = DATA / filename
    with path.open(encoding='utf-8-sig', newline='') as f:
        existing = list(csv.reader(f))
    ids = {r[0] for r in existing[1:]}
    if any(row[0] in ids for row in rows):
        raise ValueError(f'Already present in {filename}')
    with path.open('a', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        writer.writerows(rows)

append('products.csv', [
    ['PROD-WEST','Cowboy Outfit Set','Product','CrunchCo','Assortment','Western',''],
    ['PROD-RIDE','Horse Riding Set','Product','CrunchCo','Assortment','Equestrian',''],
    ['PART-COLT','Colt Peacemaker','Part','','Component','Western',''],
    ['PART-AMMO','Cartridges','Part','','Component','Western',''],
    ['PART-BELT','Cowboy Belt','Part','','Component','Western',''],
    ['PART-PANTS','Cowboy Trousers','Part','','Component','Western',''],
    ['PART-SADDLE','Riding Saddle','Part','','Component','Equestrian',''],
    ['PART-BRIDLE','Bridle','Part','','Component','Equestrian',''],
    ['PART-BOOTS','Western Riding Boots','Part','','Component','Equestrian',''],
    ['PART-SPURS','Riding Spurs','Part','','Component','Equestrian',''],
])
items = [('PROD-WEST', x) for x in ['PART-COLT','PART-AMMO','PART-BELT','PART-PANTS']] + [('PROD-RIDE', x) for x in ['PART-SADDLE','PART-BRIDLE','PART-BOOTS','PART-SPURS']]
append('BOM.csv', [[f'BOM-WEST-{i:02}', p, x, '', 1, 'EACH', 'NO', ''] for i, (p, x) in enumerate(items, 1)])
append('purchaseOrders.csv', [['PO-WEST-001','ARSENAL','Open','2026-12-01','LOC-WARE-001','4000','USD','2026-12-14','2026-12-18'], ['PO-RIDE-001','BHV','Open','2026-12-02','LOC-WARE-001','2400','USD','2026-12-12','2026-12-16']])
append('purchaseOrderLines.csv', [[f'PO-WEST-001-{n}', 'PO-WEST-001', n, item, 20, 'Each', 'Active', 1000, 'USD'] for n, item in zip([10,20,30,40], ['PART-COLT','PART-AMMO','PART-BELT','PART-PANTS'])] + [[f'PO-RIDE-001-{n}', 'PO-RIDE-001', n, item, 20, 'Each', 'Active', 600, 'USD'] for n, item in zip([10,20,30,40], ['PART-SADDLE','PART-BRIDLE','PART-BOOTS','PART-SPURS'])])
append('salesOrders.csv', [['SO-WEST-001','DAVOUT','Open','Sales','2026-12-08','LOC-CUST-DAVOUT', '1200','USD','2026-12-16','2026-12-20','2026-12-16','2026-12-20'], ['SO-RIDE-001','NEY','Open','Sales','2026-12-09','LOC-CUST-NEY','900','USD','2026-12-17','2026-12-21','2026-12-17','2026-12-21']])
append('salesOrderLines.csv', [['SO-WEST-001-10','SO-WEST-001',10,'PROD-WEST',4,'Each','Active',1200,'USD'], ['SO-RIDE-001-10','SO-RIDE-001',10,'PROD-RIDE',3,'Each','Active',900,'USD']])
append('productInventory.csv', [[f'INV-WEST-{i:02}','LOC-WARE-001',item,10,'Each',''] for i, item in enumerate(['PART-COLT','PART-AMMO','PART-BELT','PART-PANTS','PART-SADDLE','PART-BRIDLE','PART-BOOTS','PART-SPURS'],1)])
append('supplyShipments.csv', [['SHIP-RIDE-001','BHV','Shipped','CAR-HORS','BHV','LOC-WARE-001','2026-12-10 09:00:00','2026-12-15 09:00:00','','2026-12-16 09:00:00','2026-12-16 09:00:00','Truck','']])
append('supplyShipmentLines.csv', [[f'SHIP-RIDE-001-{n}','SHIP-RIDE-001',n,f'PO-RIDE-001-{n}','PO-RIDE-001',n,item,20,'Each'] for n, item in zip([10,20,30,40], ['PART-SADDLE','PART-BRIDLE','PART-BOOTS','PART-SPURS'])])
