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
                      'TDAForecastLine', 'TDAGameRun', 'TDAGameOrder', 'TDAEmployee', 'TDAEmployeeShift', 'TDAAttendance', 'TDATeamPriority', 'TDAWarehouseTask', 'TDATaskWork', 'TDAHistoryWeek', 'TDAHistoryDemand', 'TDAHistoryStock', 'TDAAlert', 'TDAReservationControl', 'TDAInventoryBlock'):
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
            'TDAAlert': 'AlertType, ProductID, Message, CreatedAt, CommunicatedAt, CommunicationBatch',
            'TDAReservationControl': 'Revision',
            'TDAInventoryBlock': 'InventoryID, BlockType, Active, Reason, ReadingID, ChangedAt',
            'TDAEmployee': 'RunID, Name, TeamCode, TeamPosition',
            'TDAEmployeeShift': 'RunID, EmployeeID, WorkDate, PlannedHours, InstructedAt',
            'TDAAttendance': 'RunID, EmployeeID, WorkDate, Status, AbsentUntil, Probability, Draw, OvertimeHistory, StartedAt, DecidedAt',
            'TDATeamPriority': 'RunID, TeamCode, Priority, EffectiveAt, UpdatedBy',
            'TDAWarehouseTask': 'RunID, RequestID, TaskType, SourceID, WeightKg, CompletedKg, Status, CreatedAt, CompletedAt',
            'TDATaskWork': 'RunID, TaskID, EmployeeID, WorkDate, StartedAt, EndedAt, CompletedKg',
        }
        statements.append(('TDAOrderPackage', 'SELECT ID,RunID,OrderID,Status,WeightKg,CreatedAt,ReadyAt,PickedUpAt,ShipmentID FROM SC_Data.TDAOrderPackage WHERE 1=0'))
        statements.append(('TDAOrderPackageItem', 'SELECT ID,PackageID,SalesOrderLineID,InventoryID,ProductID,Quantity,UnitWeightKg,UnitPrice,Currency FROM SC_Data.TDAOrderPackageItem WHERE 1=0'))
        statements.append(('TDAStorageSegment', 'SELECT ID,RunID,InventoryID,Quantity,UnitWeightKg,RateUSDPerKgHour,StartedAt,EndedAt,EndReason,TargetID FROM SC_Data.TDAStorageSegment WHERE 1=0'))
        statements.append(('TDAProductSalePrice', 'SELECT ProductID,UnitPrice,Currency,Source FROM SC_Data.TDAProductSalePrice WHERE 1=0'))
        statements.append(('TDAProductSupplierWeight', 'SELECT ProductSupplierID, UnitWeightKg, Source FROM SC_Data.TDAProductSupplierWeight WHERE 1=0'))
        statements.append(('TDAInventoryProvenance', 'SELECT InventoryID, ProductSupplierID, UnitWeightKg, UnitPrice, Currency, Source FROM SC_Data.TDAInventoryProvenance WHERE 1=0'))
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
        # CREATE TABLE IF NOT EXISTS does not add constraints to an existing table.
        for constraint, ddl in (
            ('TDAInventoryBlockPair', 'ALTER TABLE SC_Data.TDAInventoryBlock ADD CONSTRAINT TDAInventoryBlockPair UNIQUE (InventoryID, BlockType)'),
            ('TDAInventoryBlockReadingFK', 'ALTER TABLE SC_Data.TDAInventoryBlock ADD CONSTRAINT TDAInventoryBlockReadingFK FOREIGN KEY (ReadingID) REFERENCES SC_Data.TDAEnvironmentReading (ID)'),
        ):
            check = ("SELECT COUNT(*) FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS WHERE TABLE_SCHEMA='SC_Data' "
                     "AND TABLE_NAME='TDAInventoryBlock' AND CONSTRAINT_NAME='" + constraint + "'")
            commands.append(
                'IF \'failed { TRY { SET c=##class(%SQL.Statement).%ExecDirect(,"' + check + '") '
                'IF c.%SQLCODE<0 { SET failed=1 WRITE "MODEL_CONSTRAINT_CHECK_ERROR ' + constraint + ' ",c.%SQLCODE," ",c.%Message,! } '
                'ELSE { IF c.%Next() { IF c.%GetData(1)=0 { SET r=##class(%SQL.Statement).%ExecDirect(,"' + ddl + '") '
                'IF r.%SQLCODE<0 { SET failed=1 WRITE "MODEL_CONSTRAINT_ERROR ' + constraint + ' ",r.%SQLCODE," ",r.%Message,! } } } '
                'ELSE { SET failed=1 WRITE "MODEL_CONSTRAINT_CHECK_EMPTY ' + constraint + '",! } } } '
                'CATCH ex { SET failed=1 WRITE "MODEL_CONSTRAINT_EXCEPTION ' + constraint + ' ",ex.DisplayString(),! } }')
        check = ("SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='SC_Data' "
                 "AND TABLE_NAME='TDAInventoryProvenance' AND COLUMN_NAME='SourceInventoryID'")
        ddl = 'ALTER TABLE SC_Data.TDAInventoryProvenance ADD SourceInventoryID VARCHAR(256)'
        commands.append(
            'IF \'failed { SET c=##class(%SQL.Statement).%ExecDirect(,"' + check + '") '
            'IF c.%SQLCODE<0 { SET failed=1 WRITE "PROVENANCE_CHECK_ERROR ",c.%Message,! } '
            'ELSE { IF c.%Next(),c.%GetData(1)=0 { SET r=##class(%SQL.Statement).%ExecDirect(,"' + ddl + '") '
            'IF r.%SQLCODE<0 { SET failed=1 WRITE "PROVENANCE_ALTER_ERROR ",r.%Message,! } } } }')
        for column, definition in (('SalesOrderLineID', 'VARCHAR(256)'), ('SoldQuantity', 'NUMERIC(18,3)')):
            check = ("SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='SC_Data' "
                     "AND TABLE_NAME='TDAOrderPackage' AND COLUMN_NAME='" + column + "'")
            ddl = 'ALTER TABLE SC_Data.TDAOrderPackage ADD ' + column + ' ' + definition
            commands.append(
                'IF \'failed { SET c=##class(%SQL.Statement).%ExecDirect(,"' + check + '") '
                'IF c.%SQLCODE<0 { SET failed=1 WRITE "PACKAGE_COLUMN_CHECK_ERROR ",c.%Message,! } '
                'ELSE { IF c.%Next(),c.%GetData(1)=0 { SET r=##class(%SQL.Statement).%ExecDirect(,"' + ddl + '") '
                'IF r.%SQLCODE<0 { SET failed=1 WRITE "PACKAGE_COLUMN_ERROR ",r.%Message,! } } } }')
        check = ("SELECT COUNT(*) FROM INFORMATION_SCHEMA.TABLE_CONSTRAINTS WHERE TABLE_SCHEMA='SC_Data' "
                 "AND TABLE_NAME='TDAOrderPackage' AND CONSTRAINT_NAME='TDAOrderPackageOrder'")
        commands.append(
            'IF \'failed { SET c=##class(%SQL.Statement).%ExecDirect(,"' + check + '") '
            'IF c.%SQLCODE<0 { SET failed=1 WRITE "PACKAGE_CONSTRAINT_CHECK_ERROR ",c.%Message,! } '
            'ELSE { IF c.%Next(),c.%GetData(1)>0 { SET r=##class(%SQL.Statement).%ExecDirect(,"ALTER TABLE SC_Data.TDAOrderPackage DROP CONSTRAINT TDAOrderPackageOrder") '
            'IF r.%SQLCODE<0 { SET failed=1 WRITE "PACKAGE_CONSTRAINT_ERROR ",r.%Message,! } } } }')
        # Older game runs keep a SQL NULL snapshot; never invent their historical settings.
        check = ("SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='SC_Data' "
                 "AND TABLE_NAME='TDAGameRun' AND COLUMN_NAME='SettingsSnapshot'")
        ddl = 'ALTER TABLE SC_Data.TDAGameRun ADD SettingsSnapshot VARCHAR(16000)'
        commands.append(
            'IF \'failed { TRY { SET c=##class(%SQL.Statement).%ExecDirect(,"' + check + '") '
            'IF c.%SQLCODE<0 { SET failed=1 WRITE "MODEL_COLUMN_CHECK_ERROR SettingsSnapshot ",c.%SQLCODE,! } '
            'ELSE { IF c.%Next() { IF c.%GetData(1)=0 { SET r=##class(%SQL.Statement).%ExecDirect(,"' + ddl + '") '
            'IF r.%SQLCODE<0 { SET failed=1 WRITE "MODEL_COLUMN_ERROR SettingsSnapshot ",r.%SQLCODE," ",r.%Message,! } } } '
            'ELSE { SET failed=1 WRITE "MODEL_COLUMN_CHECK_EMPTY SettingsSnapshot",! } } } '
            'CATCH ex { SET failed=1 WRITE "MODEL_COLUMN_EXCEPTION SettingsSnapshot ",ex.DisplayString(),! } }')
        commands.append('IF \'failed { SET r=##class(%SQL.Statement).%ExecDirect(,"SELECT SettingsSnapshot FROM SC_Data.TDAGameRun WHERE 1=0") IF r.%SQLCODE<0 { SET failed=1 WRITE "MODEL_COLUMN_VERIFY_ERROR SettingsSnapshot ",r.%SQLCODE,! } }')
        check = ("SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='SC_Data' "
                 "AND TABLE_NAME='TDAGoodsReceiptLine' AND COLUMN_NAME='ShipmentLineID'")
        ddl = 'ALTER TABLE SC_Data.TDAGoodsReceiptLine ADD ShipmentLineID VARCHAR(256)'
        commands.append(
            'IF \'failed { TRY { SET c=##class(%SQL.Statement).%ExecDirect(,"' + check + '") '
            'IF c.%SQLCODE<0 { SET failed=1 WRITE "MODEL_COLUMN_CHECK_ERROR ShipmentLineID ",c.%SQLCODE,! } '
            'ELSE { IF c.%Next() { IF c.%GetData(1)=0 { SET r=##class(%SQL.Statement).%ExecDirect(,"' + ddl + '") '
            'IF r.%SQLCODE<0 { SET failed=1 WRITE "MODEL_COLUMN_ERROR ShipmentLineID ",r.%SQLCODE," ",r.%Message,! } } } '
            'ELSE { SET failed=1 WRITE "MODEL_COLUMN_CHECK_EMPTY ShipmentLineID",! } } } '
            'CATCH ex { SET failed=1 WRITE "MODEL_COLUMN_EXCEPTION ShipmentLineID ",ex.DisplayString(),! } }')
        commands.append('IF \'failed { SET r=##class(%SQL.Statement).%ExecDirect(,"SELECT ShipmentLineID FROM SC_Data.TDAGoodsReceiptLine WHERE 1=0") IF r.%SQLCODE<0 { SET failed=1 WRITE "MODEL_COLUMN_VERIFY_ERROR ShipmentLineID ",r.%SQLCODE,! } }')
        check = ("SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='SC_Data' "
                 "AND TABLE_NAME='TDAWarehouseTask' AND COLUMN_NAME='ProgressFine'")
        ddl = 'ALTER TABLE SC_Data.TDAWarehouseTask ADD ProgressFine NUMERIC(18,9)'
        commands.append(
            'IF \'failed { TRY { SET c=##class(%SQL.Statement).%ExecDirect(,"' + check + '") '
            'IF c.%SQLCODE<0 { SET failed=1 WRITE "MODEL_COLUMN_CHECK_ERROR ProgressFine ",c.%SQLCODE,! } '
            'ELSE { IF c.%Next() { IF c.%GetData(1)=0 { SET r=##class(%SQL.Statement).%ExecDirect(,"' + ddl + '") '
            'IF r.%SQLCODE<0 { SET failed=1 WRITE "MODEL_COLUMN_ERROR ProgressFine ",r.%SQLCODE," ",r.%Message,! } } } '
            'ELSE { SET failed=1 WRITE "MODEL_COLUMN_CHECK_EMPTY ProgressFine",! } } } '
            'CATCH ex { SET failed=1 WRITE "MODEL_COLUMN_EXCEPTION ProgressFine ",ex.DisplayString(),! } }')
        commands.append('IF \'failed { SET r=##class(%SQL.Statement).%ExecDirect(,"SELECT ProgressFine FROM SC_Data.TDAWarehouseTask WHERE 1=0") IF r.%SQLCODE<0 { SET failed=1 WRITE "MODEL_COLUMN_VERIFY_ERROR ProgressFine ",r.%SQLCODE,! } }')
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
