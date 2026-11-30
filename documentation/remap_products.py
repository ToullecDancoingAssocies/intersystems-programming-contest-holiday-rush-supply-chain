import csv
import re
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / 'data'
products = [
    ('PROD001', 'PROD-XMAS', 'Christmas Decoration Set', 'Christmas'),
    ('PROD002', 'PROD-FAITH', 'Orthodox Catechism Set', 'Faith'),
    ('PROD003', 'PROD-AID', 'First Aid Kit', 'First Aid'),
    ('PROD004', 'PROD-SCOUT', 'Scouting Set', 'Scouting'),
    ('PROD005', 'PROD-CHEESE', 'Cheese and Wine Selection', 'Food'),
    ('PROD006', 'PROD-GOURMET', 'Gourmet Food Selection', 'Food'),
    ('PROD007', 'PROD-PARTY', 'Festive Costume and Party Set', 'Party'),
    ('PROD008', 'PROD-GIFTS', 'Gifts and Entertainment Set', 'Gifts'),
]
parts = [
    ('PART001', 'PART-FIR', 'Nordmann Fir Tree', 'Christmas'),
    ('PART002', 'PART-LIGHTS', 'Christmas Lights', 'Christmas'),
    ('PART003', 'PART-DECOR', 'Christmas Ornaments and Nativity Figurines Set', 'Christmas'),
    ('PART004', 'PART-BIBLE', 'Orthodox Bible', 'Faith'),
    ('PART005', 'PART-SAINTS', 'Lives of the Saints', 'Faith'),
    ('PART006', 'PART-LADDER', 'The Ladder of Divine Ascent', 'Faith'),
    ('PART007', 'PART-PHILO', 'The Philokalia', 'Faith'),
    ('PART008', 'PART-AID', 'First Aid Supplies Kit', 'First Aid'),
    ('PART009', 'PART-UNIFORM', 'Scouting Clothing and Hiking Boots Set', 'Scouting'),
    ('PART010', 'PART-SCOUT', 'Scouting for Boys and French Opinel Knife Set', 'Scouting'),
    ('PART011', 'PART-BRIE', 'Brie de Meaux and Cheese Knife Set', 'Food'),
    ('PART012', 'PART-WINE', 'Bordeaux Red Wine, Dark Chocolate and Raspberries Set', 'Food'),
    ('PART013', 'PART-DELI', 'Duck Foie Gras, Serrano Ham, Fig Jam and Parmesan Set', 'Food'),
    ('PART014', 'PART-COSTUME', 'Costume and Party Supplies Set', 'Party'),
    ('PART015', 'PART-XBOX', 'Xbox Series X and GTA 6 Bundle', 'Gifts'),
    ('PART016', 'PART-DRONE', 'Drone and Scooter Set', 'Gifts'),
]
mapping = {old: new for old, new, _, _ in products + parts}
pattern = re.compile(r'\b(?:PROD00[1-8]|PART0(?:0[1-9]|1[0-6]))\b')
for path in DATA.glob('*.csv'):
    if path.name in ('products.csv', 'BOM.csv'):
        continue
    content = path.read_bytes().decode('utf-8-sig')
    updated = pattern.sub(lambda m: mapping[m.group()], content)
    if content != updated:
        path.write_bytes(updated.encode('utf-8'))

with (DATA / 'products.csv').open(encoding='utf-8-sig', newline='') as f:
    reader = csv.DictReader(f)
    fields = reader.fieldnames
    rows = list(reader)
details = {old: (new, name, family) for old, new, name, family in products + parts}
for row in rows:
    if row['ID'] in details:
        row['ID'], row['Name'], row['Family'] = details[row['ID']]
        row['Category'] = 'Assortment' if row['Type'] == 'Product' else 'Component'
with (DATA / 'products.csv').open('w', encoding='utf-8', newline='') as f:
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)

composition = [
    ('PROD-XMAS', ['PART-FIR', 'PART-LIGHTS', 'PART-DECOR']),
    ('PROD-FAITH', ['PART-BIBLE', 'PART-SAINTS', 'PART-LADDER', 'PART-PHILO']),
    ('PROD-AID', ['PART-AID']),
    ('PROD-SCOUT', ['PART-UNIFORM', 'PART-SCOUT']),
    ('PROD-CHEESE', ['PART-BRIE', 'PART-WINE']),
    ('PROD-GOURMET', ['PART-DELI']),
    ('PROD-PARTY', ['PART-COSTUME']),
    ('PROD-GIFTS', ['PART-XBOX', 'PART-DRONE']),
]
with (DATA / 'BOM.csv').open('w', encoding='utf-8', newline='') as f:
    writer = csv.writer(f)
    writer.writerow(['bomid', 'ProductId', 'ItemId', 'Parent Item Id', 'Quantity', 'Unit of Measure', 'Is Alternate', 'SubstituteFor'])
    i = 0
    for product, items in composition:
        for item in items:
            writer.writerow([f'BOM-{i:04}', product, item, '', 1, 'EACH', 'NO', ''])
            i += 1
