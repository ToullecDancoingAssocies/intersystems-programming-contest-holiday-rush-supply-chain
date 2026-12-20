"""Create a forecast and supplier order in the browser against real IRIS."""
import importlib.util
import os
from pathlib import Path
import subprocess
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('fixture', ROOT / 'tests' / 'TDA-TestEnvironmentRest.py')
fixture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture)


class FrontendSupplyTests(unittest.TestCase):
    def test_forecast_and_supplier_order(self):
        suffix = uuid.uuid4().hex
        product, association = 'TDA-UISUP-' + suffix, 'TDA-UISUPPS-' + suffix
        fixture.sql_batch([
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + product + "','UI supplier fixture','EACH')",
            "INSERT INTO SC_Data.ProductSupplier (uid,productId,supplierId,unitPrice,currency,unitOfMeasure,leadTime,leadTimeUnit) VALUES ('" + association + "','" + product + "','ARSENAL',10,'USD','EACH',1,'DAY')",
            "INSERT INTO SC_Data.TDAProductSupplierWeight (ProductSupplierID,UnitWeightKg,Source) VALUES ('" + association + "',1,'TEST')",
        ])
        try:
            env = dict(os.environ, TDA_UI_PRODUCT=product)
            result = subprocess.run(['node', str(ROOT / 'tests' / 'TDA-TestFrontend.cjs')], env=env, text=True, capture_output=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAForecastLine WHERE ProductID='" + product + "' AND Quantity=3"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.PurchaseOrderLine WHERE productId='" + product + "'"), 1)
        finally:
            fixture.sql_batch(["UPDATE SC_Data.PurchaseOrder SET orderStatus='Cancelled' WHERE uid IN (SELECT purchaseOrderId FROM SC_Data.PurchaseOrderLine WHERE productId='" + product + "')", "UPDATE SC_Data.TDASimulationEvent SET Status='CANCELLED' WHERE EventType='SUPPLIER_ORDER' AND Payload LIKE '%" + product + "%'"])


if __name__ == '__main__':
    unittest.main()
