"""Supprime les donnees des tables CSV et verifie que chaque table est vide.

Attention : ce test efface reellement toutes les lignes des tables indiquees.
Il supprime aussi les fichiers du repertoire des journaux d'import.
Le referentiel SC_Data.UnitOfMeasure n'est pas supprime.
"""
import os
from pathlib import Path
import subprocess
import unittest


LOG_DIR = Path(__file__).resolve().parents[1] / 'external' / 'dur' / 'tda-import-logs'


# Ordre inverse des dependances entre les fichiers importes.
TABLES = (
    'SC_Data.ShipmentCostObservation', 'SC_Data.ComponentSubstitution',
    'SC_Data.PreparationCapacity', 'SC_Data.InventoryLoss',
    'SC_Data.StockReservation', 'SC_Data.HumidityReading', 'SC_Data.HumidityPolicy',
    'SC_Data.SalesShipmentLine', 'SC_Data.SalesShipment',
    'SC_Data.SalesOrderLine', 'SC_Data.SalesOrder',
    'SC_Data.SupplyShipmentLine', 'SC_Data.SupplyShipment',
    'SC_Data.PurchaseOrderLine', 'SC_Data.PurchaseOrder',
    'SC_Data.DemandPlan', 'SC_Data.InventoryThreshold', 'SC_Data.ProductInventory',
    'SC_Data.BOM', 'SC_Data.ProductSupplier', 'SC_Data.Carrier', 'SC_Data.Customer',
    'SC_Data.Supplier', 'SC_Data.Product', 'SC_Data.Location',
)


def build_iris_commands():
    commands = ['SET failed=0', 'TSTART']
    for table in TABLES:
        commands.append(
            'IF \'failed { TRY { SET r=##class(%SQL.Statement).%ExecDirect(,"DELETE FROM '
            + table + '") IF r.%SQLCODE<0 { SET failed=1 WRITE "DELETE_ERROR '
            + table + ' ",r.%SQLCODE," ",r.%Message,! } } '
            'CATCH ex { SET failed=1 WRITE "DELETE_EXCEPTION '
            + table + ' ",ex.DisplayString(),! } }'
        )
    for table in TABLES:
        commands.append(
            'IF \'failed { TRY { SET r=##class(%SQL.Statement).%ExecDirect(,"SELECT COUNT(1) AS Total FROM '
            + table + '") IF r.%SQLCODE<0 { SET failed=1 WRITE "COUNT_ERROR '
            + table + ' ",r.%SQLCODE," ",r.%Message,! } '
            'ELSEIF \'r.%Next() { SET failed=1 WRITE "COUNT_NO_RESULT '
            + table + '",! } ELSE { SET n=r.%Get("Total") WRITE "COUNT '
            + table + '=",n,! IF n\'=0 SET failed=1 } } '
            'CATCH ex { SET failed=1 WRITE "COUNT_EXCEPTION '
            + table + ' ",ex.DisplayString(),! } }'
        )
    commands.extend([
        'IF failed TROLLBACK',
        "IF 'failed TCOMMIT",
        'IF failed WRITE "TDA_DELETE_ROLLBACK",!',
        'IF \'failed WRITE "TDA_DELETE_COMMIT",!',
        'HALT',
    ])
    return '\n'.join(commands) + '\n'


class DeleteImportedDataTests(unittest.TestCase):
    def test_delete_and_verify_all_imported_tables(self):
        # Refuse les liens afin de ne pas supprimer hors du repertoire attendu.
        if LOG_DIR.exists():
            self.assertTrue(LOG_DIR.is_dir() and not LOG_DIR.is_symlink(), str(LOG_DIR))
            self.assertFalse(any(path.is_symlink() for path in LOG_DIR.iterdir()),
                             'Le repertoire des journaux contient un lien symbolique')
        container = os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur')
        instance = os.environ.get('TDA_IRIS_INSTANCE', 'IRIS')
        namespace = os.environ.get('TDA_IRIS_NAMESPACE', 'SC')
        result = subprocess.run(
            ['docker', 'exec', '-i', container, 'iris', 'session', instance, '-U', namespace],
            input=build_iris_commands(), text=True, capture_output=True, timeout=300,
        )
        output = result.stdout + result.stderr
        print(output)
        self.assertEqual(result.returncode, 0, output)
        self.assertIn('TDA_DELETE_COMMIT', output)
        self.assertNotIn('TDA_DELETE_ROLLBACK', output)
        for table in TABLES:
            self.assertIn('COUNT ' + table + '=0', output)

        # Cette etape suit le COMMIT : elle ne peut pas etre annulee par IRIS.
        if LOG_DIR.exists():
            for path in LOG_DIR.iterdir():
                if path.is_file() and not path.is_symlink():
                    path.unlink()
            remaining = [path.name for path in LOG_DIR.iterdir() if path.is_file() or path.is_symlink()]
            self.assertEqual(remaining, [], 'Fichiers restants dans {} : {}'.format(LOG_DIR, remaining))
        print('Journaux supprimes dans {}'.format(LOG_DIR))


if __name__ == '__main__':
    unittest.main(verbosity=2)
