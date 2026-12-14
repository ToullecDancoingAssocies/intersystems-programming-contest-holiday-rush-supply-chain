"""Prepare et controle les tables d'extension dans une instance IRIS reelle."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reference_data', ROOT / 'tests' / 'TDA-TestReferenceData.py')
reference = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reference)

MODEL_FILES = ('TDA-create-unit-of-measure.sql', 'TDA-create-humidity-policy.sql',
               'TDA-create-component-substitution.sql', 'TDA-custom-tables.sql',
               'TDA-simulation-tables.sql', 'TDA-warehouse-settings.sql')
EXTENSION_TABLES = {'SC_Data.HumidityPolicy', 'SC_Data.HumidityReading',
                    'SC_Data.StockReservation', 'SC_Data.InventoryLoss',
                    'SC_Data.PreparationCapacity', 'SC_Data.ComponentSubstitution',
                    'SC_Data.ShipmentCostObservation'}


class CreateModelTests(unittest.TestCase):
    def test_create_and_check_models(self):
        statements = []
        for filename in MODEL_FILES:
            for statement in reference.sql_statements(filename):
                if statement.upper().startswith('CREATE TABLE'):
                    statements.append((filename, statement))

        mapping = json.loads((ROOT / 'models' / 'TDA-import-mapping.json').read_text(encoding='utf-8'))
        checks = {'SC_Data.UnitOfMeasure': {'ID', 'Code', 'Label', 'SIUnitId', 'ConversionFactor'}}
        for entry in mapping.values():
            if entry['table'] in EXTENSION_TABLES:
                columns = checks.setdefault(entry['table'], set())
                columns.add(entry.get('key_target', 'uid'))
                columns.update(column['target'] for column in entry['columns'])
        self.assertEqual(set(checks) - {'SC_Data.UnitOfMeasure'}, EXTENSION_TABLES)
        for table, columns in sorted(checks.items()):
            statements.append((table, 'SELECT ' + ', '.join(sorted(columns)) + ' FROM ' + table + ' WHERE 1=0'))
        for table in ('TDAReceiptStatus', 'TDAItemCondition', 'TDAReceiptReason',
                      'TDAWarehouseArea', 'TDAStorageCell', 'TDACellInventory', 'TDAStockMovement',
                      'TDAGoodsReceipt', 'TDAGoodsReceiptLine', 'TDAEnvironmentReading',
                      'TDAItemEnvironmentPolicy', 'TDAControlCommand', 'TDAControlResult',
                      'TDAPickupRequest', 'TDAPickupRequestLine', 'TDAPickupEvent',
                      'TDADeliveryNote', 'TDADeliveryNoteLine', 'TDAOperationalRequest',
                      'TDASimulationRun', 'TDASimulationEvent', 'TDAForecastDecision',
                      'TDAForecastLine', 'TDAGameRun', 'TDAGameOrder', 'TDAHistoryWeek', 'TDAHistoryDemand', 'TDAHistoryStock'):
            statements.append((table, 'SELECT ID FROM SC_Data.' + table + ' WHERE 1=0' if table not in
                               ('TDAReceiptStatus', 'TDAItemCondition', 'TDAReceiptReason') else
                               'SELECT Code, Label FROM SC_Data.' + table + ' WHERE 1=0'))
        required_columns = {
            'TDAHistoryWeek': 'ISOYear, ISOWeek, OrderCount, AssortmentCount, Source',
            'TDAHistoryDemand': 'WeekID, ProductID, DirectQuantity, AssortmentQuantity, UoM',
            'TDAHistoryStock': 'WeekID, AreaID, ProductID, Quantity, UoM',
            'TDAOperationalRequest': 'RequestType, RequestedAt, Payload, Status',
            'TDAStorageCell': 'AreaID, CellNumber',
            'TDAGoodsReceiptLine': 'ReceiptID, ProductID, ExpectedQuantity, CountedQuantity, AcceptedQuantity, RejectedQuantity, ConditionCode, ReasonCode',
            'TDAEnvironmentReading': 'AreaID, ObservedAt, Temperature, Humidity, Source',
            'TDAItemEnvironmentPolicy': 'ProductID, TemperatureMin, TemperatureMax, HumidityMin, HumidityMax, Severity, ExposureMinutes, DefinedBy',
        }
        for table, columns in required_columns.items():
            statements.append((table, 'SELECT ' + columns + ' FROM SC_Data.' + table + ' WHERE 1=0'))

        commands = ['SET failed=0']
        for label, statement in statements:
            sql = statement.replace('"', '""').replace('\n', ' ')
            commands.append(
                'IF \'failed { TRY { SET r=##class(%SQL.Statement).%ExecDirect(,"' + sql
                + '") IF r.%SQLCODE<0 { SET failed=1 WRITE "MODEL_SQL_ERROR '
                + label + ' ",r.%SQLCODE," ",r.%Message,! } } '
                'CATCH ex { SET failed=1 WRITE "MODEL_SQL_EXCEPTION '
                + label + ' ",ex.DisplayString(),! } }')
        commands.extend(['IF failed { WRITE "TDA_MODELS_FAILED",! } ELSE { WRITE "TDA_MODELS_OK",! }', 'HALT'])
        result = subprocess.run(
            ['docker', 'exec', '-i', os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur'),
             'iris', 'session', os.environ.get('TDA_IRIS_INSTANCE', 'IRIS'),
             '-U', os.environ.get('TDA_IRIS_NAMESPACE', 'SC')],
            input='\n'.join(commands) + '\n', text=True, capture_output=True, timeout=300)
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, output)
        self.assertIn('TDA_MODELS_OK', output)
        self.assertNotIn('TDA_MODELS_FAILED', output)


if __name__ == '__main__':
    unittest.main(verbosity=2)
