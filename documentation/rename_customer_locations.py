from pathlib import Path
import re

data = Path(__file__).resolve().parent.parent / 'data'
names = ['DAVOUT', 'NEY', 'LANNES', 'MASSENA', 'SUCHET', 'SOULT', 'OUDINOT', 'BERTHIER', 'BERNADOTTE', 'MURAT']
mapping = {f'LOC-CUST-{i}': f'LOC-CUST-{name}' for i, name in enumerate(names, 1)}
pattern = re.compile(r'\bLOC-CUST-(?:10|[1-9])\b')
for path in data.glob('*.csv'):
    content = path.read_bytes().decode('utf-8-sig')
    updated = pattern.sub(lambda match: mapping[match.group()], content)
    if updated != content:
        path.write_bytes(updated.encode('utf-8'))
