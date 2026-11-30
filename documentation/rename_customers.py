from pathlib import Path

data = Path(__file__).resolve().parent.parent / 'data'
entries = [
    ('CUST001', 'DAVOUT', 'Main Street Market', 'Louis-Nicolas Davout', '14 rue d’Auerstaedt', 'Paris', 'Île-de-France'),
    ('CUST002', 'NEY', 'Evergreen Grocers', 'Michel Ney', '22 boulevard d’Elchingen', 'Lyon', 'Auvergne-Rhône-Alpes'),
    ('CUST003', 'LANNES', 'Hearthside Gifts', 'Jean Lannes', '8 avenue de Montebello', 'Marseille', 'Provence-Alpes-Côte d’Azur'),
    ('CUST004', 'MASSENA', 'Northpoint Foods', 'André Masséna', '37 rue de Zurich', 'Lille', 'Hauts-de-France'),
    ('CUST005', 'SUCHET', 'Riverbend Pharmacy', 'Louis-Gabriel Suchet', '16 boulevard de Tarragone', 'Paris', 'Île-de-France'),
    ('CUST006', 'SOULT', 'Corner Pantry', 'Jean-de-Dieu Soult', '45 avenue d’Austerlitz', 'Lyon', 'Auvergne-Rhône-Alpes'),
    ('CUST007', 'OUDINOT', 'Lakeview Supermarket', 'Nicolas-Charles Oudinot', '29 rue de Wagram', 'Marseille', 'Provence-Alpes-Côte d’Azur'),
    ('CUST008', 'BERTHIER', 'Snowcap Outfitters', 'Louis-Alexandre Berthier', '11 boulevard de Neuchâtel', 'Lille', 'Hauts-de-France'),
    ('CUST009', 'BERNADOTTE', 'Hilltop General Store', 'Jean-Baptiste Bernadotte', '63 avenue de Pau', 'Paris', 'Île-de-France'),
    ('CUST010', 'MURAT', 'Giftly Online', 'Joachim Murat', '6 rue de Naples', 'Lyon', 'Auvergne-Rhône-Alpes'),
]

for path in data.glob('*.csv'):
    raw = path.read_bytes().decode('utf-8-sig')
    original = raw
    for old, new, old_name, name, street, city, state in entries:
        raw = raw.replace(old, new)
        if path.name == 'customers.csv':
            raw = raw.replace(old_name, name)
    if path.name == 'locations.csv' and '120 Main St,Lancaster' in raw:
        lines = raw.splitlines(keepends=True)
        for index, entry in enumerate(entries, 1):
            _, _, _, name, street, city, state = entry
            location = f'LOC-CUST-{index}'
            matches = [i for i, line in enumerate(lines) if line.startswith(location + ',')]
            if len(matches) != 1:
                raise ValueError(f'Expected one location for {location}')
            i = matches[0]
            ending = '\r\n' if lines[i].endswith('\r\n') else '\n'
            lines[i] = ','.join([location, name, 'Customer', 'Active', street, city, state, 'France', '', '']) + ending
        raw = ''.join(lines)
    if raw != original:
        path.write_bytes(raw.encode('utf-8'))
