"""Exercise expiration decisions in the browser against fixture lots in IRIS."""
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


class FrontendExpiryTests(unittest.TestCase):
    def test_expiration_correction_and_loss(self):
        suffix = uuid.uuid4().hex
        product, association, correction, lost = ('TDA-' + kind + '-' + suffix for kind in ('UIEXP','UIEXPPS','UIEXPC','UIEXPL'))
        block1, block2 = uuid.uuid4().hex, uuid.uuid4().hex
        fixture.sql_batch([
            "INSERT INTO SC_Data.Product (uid,name,defaultUom) VALUES ('" + product + "','UI expiry fixture','EACH')",
            "INSERT INTO SC_Data.ProductSupplier (uid,productId,supplierId,unitPrice,currency,unitOfMeasure) VALUES ('" + association + "','" + product + "','ARSENAL',10,'USD','EACH')",
            "INSERT INTO SC_Data.TDAProductSupplierWeight (ProductSupplierID,UnitWeightKg,Source) VALUES ('" + association + "',1,'TEST')",
            *["INSERT INTO SC_Data.ProductInventory (uid,productId,siteLocationId,locationNumber,quantity,quantityUom,lotNumber,expirationDate,storageDate) VALUES ('" + inventory + "','" + product + "','LOC-WARE-001','A-003',5,'EACH','TEST',CAST('2020-01-01 00:00:00' AS TIMESTAMP),CAST('2019-01-01 00:00:00' AS TIMESTAMP))" for inventory in (correction, lost)],
            *["INSERT INTO SC_Data.TDAInventoryProvenance (InventoryID,ProductSupplierID,UnitWeightKg,UnitPrice,Currency,Source) VALUES ('" + inventory + "','" + association + "',1,10,'USD','TEST')" for inventory in (correction, lost)],
            *["INSERT INTO SC_Data.TDAInventoryBlock (ID,InventoryID,BlockType,Active,Reason,ChangedAt) VALUES ('" + block + "','" + inventory + "','EXPIRATION',1,'EXPIRED',CURRENT_TIMESTAMP)" for block,inventory in ((block1,correction),(block2,lost))],
        ])
        try:
            env = dict(os.environ, TDA_UI_EXPIRY_INV=correction, TDA_UI_LOSS_INV=lost, TDA_UI_POLICY_PRODUCT=product)
            result = subprocess.run(['node', str(ROOT / 'tests' / 'TDA-TestFrontend.cjs')], env=env, text=True, capture_output=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.ProductInventory WHERE uid='" + correction + "' AND expirationDate=CAST('2035-01-01 00:00:00' AS TIMESTAMP)"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.ProductInventory WHERE uid='" + lost + "' AND quantity=4"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.InventoryLoss WHERE inventoryRecordId='" + lost + "'"), 1)
            self.assertEqual(fixture.sql_count("SELECT COUNT(*) FROM SC_Data.TDAItemEnvironmentPolicy WHERE ProductID='" + product + "' AND TemperatureMin=15 AND TemperatureMax=24"), 1)
        finally:
            fixture.sql_batch(["UPDATE SC_Data.ProductInventory SET quantity=0,quantityReserved=0 WHERE uid IN ('" + correction + "','" + lost + "')", "UPDATE SC_Data.TDAInventoryBlock SET Active=0 WHERE ID IN ('" + block1 + "','" + block2 + "')"])


if __name__ == '__main__':
    unittest.main()
