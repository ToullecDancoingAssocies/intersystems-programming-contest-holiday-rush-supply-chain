from pathlib import Path

data = Path(__file__).resolve().parent.parent / 'data'
ids = {'SUP-0001': 'BHV', 'SUP-0002': 'SAMARITAINE', 'SUP-0003': 'ARSENAL',
       'SUP-0004': 'MarksAndSpencer', 'SUP-0005': 'STOCKREDCROSS', 'SUP-0006': 'STOCKLOURDE'}
names = {'North Pole Confections': "Bazar de l'hôtel de ville", 'Golden Oven Bakery': 'SAMARITAINE',
         'Cocoa Ridge Chocolatiers': 'Arsenal de Brest', 'Harvest Hollow Nut Co.': 'Marks & Spencer',
         'Prairie Crunch Snacks': 'Stock Red Cross', 'Ribbon & Box Packaging': 'Stock de Lourde'}
locations = {
    'BHV': ("Bazar de l'hôtel de ville", '52 rue de Rivoli', 'Paris', 'Île-de-France', 'France', '75004'),
    'SAMARITAINE': ('SAMARITAINE', '9 rue de la Monnaie', 'Paris', 'Île-de-France', 'France', '75001'),
    'ARSENAL': ('Arsenal de Brest', 'Porte Tourville', 'Brest', 'Bretagne', 'France', '29200'),
    'MarksAndSpencer': ('Marks & Spencer', '55-63 Powis Street', 'London', 'England', 'United Kingdom', ''),
    'STOCKREDCROSS': ('Stock Red Cross', '12 boulevard des Maréchaux', 'Paris', 'Île-de-France', 'France', ''),
    'STOCKLOURDE': ('Stock de Lourde', "3 rue de Jeanne d'arc", 'Lourdes', 'Occitanie', 'France', '65100'),
}
for path in data.glob('*.csv'):
    raw = path.read_bytes().decode('utf-8-sig')
    if not any(old in raw for old in ids):
        continue
    for old, new in ids.items():
        raw = raw.replace(old, new)
    if path.name == 'suppliers.csv':
        for old, new in names.items():
            raw = raw.replace(old, new)
    if path.name == 'locations.csv':
        lines = raw.splitlines(keepends=True)
        for i, line in enumerate(lines):
            key = line.split(',', 1)[0]
            if key in locations:
                name, street, city, state, country, zip_code = locations[key]
                ending = '\r\n' if line.endswith('\r\n') else '\n'
                lines[i] = ','.join([key, name, 'Supplier', 'Active', street, city, state, country, zip_code, '']) + ending
        raw = ''.join(lines)
    path.write_bytes(raw.encode('utf-8'))
