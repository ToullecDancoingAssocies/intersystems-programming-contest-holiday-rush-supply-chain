"""Initialize Sam's approved fictional indoor limits without overwriting policies."""
import importlib.util
import json
from pathlib import Path
import uuid
import iris


def query(sql, *args):
    return list(iris.sql.prepare(sql).execute(*args))


def apply():
    iris.sql.exec('START TRANSACTION')
    try:
        spec = importlib.util.spec_from_file_location('tda_environment', '/opt/tda-python/TDA-Environment.py')
        env = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(env)
        env.lock()
        products = query("SELECT p.uid FROM SC_Data.Product p WHERE p.uid NOT LIKE 'TDA-%' AND (EXISTS (SELECT 1 FROM SC_Data.ProductInventory i WHERE i.productId=p.uid AND i.quantity>0) OR EXISTS (SELECT 1 FROM SC_Data.ProductSupplier ps WHERE ps.productId=p.uid)) ORDER BY p.uid")
        prior = query('SELECT ID,ProductID,TemperatureMin,TemperatureMax,HumidityMin,HumidityMax,Severity,ExposureMinutes,DefinedBy FROM SC_Data.TDAItemEnvironmentPolicy ORDER BY ID')
        backup_dir = Path('/external/dur/tda-environment-setup')
        backup_dir.mkdir(parents=True, exist_ok=True)
        path = backup_dir / ('before-' + uuid.uuid4().hex + '.json')
        with path.open('x', encoding='utf-8') as backup:
            json.dump({'products': [str(row[0]) for row in products], 'policies': [[None if value in (None, '') else str(value) for value in row] for row in prior]}, backup, ensure_ascii=False, indent=2)
        added = 0
        for (product,) in products:
            existing = query('SELECT ID FROM SC_Data.TDAItemEnvironmentPolicy WHERE ProductID=?', product)
            if len(existing) > 1:
                raise ValueError('Multiple environmental policies for ' + str(product))
            if existing:
                continue
            policy_id = uuid.uuid5(uuid.NAMESPACE_URL, 'tda-default-environment:' + str(product)).hex
            query('INSERT INTO SC_Data.TDAItemEnvironmentPolicy (ID,ProductID,TemperatureMin,TemperatureMax,HumidityMin,HumidityMax,Severity,ExposureMinutes,DefinedBy) VALUES (?,?,?,?,?,?,?,?,?)', policy_id, product, '16', '24', '40', '60', 'ALERT', 0, 'SAM-DEMO')
            added += 1
        iris.sql.exec('COMMIT')
        return {'products': len(products), 'added': added, 'backup': str(path)}
    except Exception:
        iris.sql.exec('ROLLBACK')
        raise
