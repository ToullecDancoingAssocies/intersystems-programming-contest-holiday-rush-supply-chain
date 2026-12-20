"""Read-only audit of selected SCO references not enforced by the local schema."""
import os
import subprocess
import sys


REFERENCES = (
    ('ProductInventory', 'productId', 'Product'),
    ('ProductInventory', 'siteLocationId', 'Location'),
    ('ProductSupplier', 'productId', 'Product'),
    ('ProductSupplier', 'supplierId', 'Supplier'),
    ('SalesOrder', 'customerId', 'Customer'),
    ('SalesOrderLine', 'productId', 'Product'),
    ('SalesShipmentLine', 'salesOrderLineId', 'SalesOrderLine'),
    ('SalesShipmentLine', 'productId', 'Product'),
    ('PurchaseOrder', 'supplierId', 'Supplier'),
    ('PurchaseOrderLine', 'productId', 'Product'),
    ('SupplyShipmentLine', 'purchaseOrderLineId', 'PurchaseOrderLine'),
    ('SupplyShipmentLine', 'productId', 'Product'),
    ('BOM', 'productId', 'Product'),
    ('BOM', 'itemId', 'Product'),
)

CROSS_CHECKS = (
    ('SalesShipmentLine.order_matches_line', 'SalesShipmentLine', 'SalesOrderLine', 'salesOrderLineId', 'salesOrderId'),
    ('SalesShipmentLine.product_matches_line', 'SalesShipmentLine', 'SalesOrderLine', 'salesOrderLineId', 'productId'),
    ('SupplyShipmentLine.order_matches_line', 'SupplyShipmentLine', 'PurchaseOrderLine', 'purchaseOrderLineId', 'purchaseOrderId'),
    ('SupplyShipmentLine.product_matches_line', 'SupplyShipmentLine', 'PurchaseOrderLine', 'purchaseOrderLineId', 'productId'),
)

INVENTORY_CHECKS = (
    ('ProductInventory.negative_quantity', 'quantity<0'),
    ('ProductInventory.negative_reserved', 'quantityReserved<0'),
    ('ProductInventory.positive_without_expiration', 'quantity>0 AND expirationDate IS NULL'),
    ('ProductInventory.positive_without_lot', "quantity>0 AND (lotNumber IS NULL OR lotNumber='')"),
    ('ProductInventory.positive_without_storage_date', 'quantity>0 AND storageDate IS NULL'),
    ('ProductInventory.positive_outside_demo_site', "quantity>0 AND siteLocationId<>'LOC-WARE-001'"),
    ('ProductInventory.positive_without_known_cell',
     'quantity>0 AND (locationNumber IS NULL OR locationNumber=\'\' OR NOT EXISTS '
     '(SELECT 1 FROM SC_Data.TDAStorageCell c WHERE c.ID=s.locationNumber))'),
    ('ProductInventory.positive_with_unknown_area',
     'quantity>0 AND EXISTS (SELECT 1 FROM SC_Data.TDAStorageCell c '
     "WHERE c.ID=s.locationNumber AND c.AreaID NOT IN ('A','B','SAMPLE'))"),
)


def main():
    checks = []
    for source, field, target in REFERENCES:
        label = source + '.' + field + '->' + target
        sql = (f'SELECT COUNT(*) FROM SC_Data.{source} s LEFT JOIN SC_Data.{target} t '
               f'ON t.uid=s.{field} WHERE s.{field} IS NOT NULL AND s.{field}<>\'\' AND t.uid IS NULL')
        checks.append((label, sql))
    for label, source, target, link, field in CROSS_CHECKS:
        sql = (f'SELECT COUNT(*) FROM SC_Data.{source} s JOIN SC_Data.{target} t ON t.uid=s.{link} '
               f'WHERE s.{field} IS NOT NULL AND s.{field}<>\'\' AND t.{field} IS NOT NULL '
               f'AND t.{field}<>\'\' AND s.{field}<>t.{field}')
        checks.append((label, sql))
    for label, predicate in INVENTORY_CHECKS:
        checks.append((label, f'SELECT COUNT(*) FROM SC_Data.ProductInventory s WHERE {predicate}'))
    commands = []
    for label, sql in checks:
        commands.append(f'SET r=##class(%SQL.Statement).%ExecDirect(,"{sql}")')
        commands.append(f'IF r.%SQLCODE<0 WRITE "AUDIT_ERROR|{label}|",r.%Message,!')
        commands.append(f'IF r.%SQLCODE=0,r.%Next() WRITE "AUDIT|{label}|",r.%GetData(1),!')
    commands.append('HALT')
    result = subprocess.run(
        ['docker', 'exec', '-i', os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur'),
         'iris', 'session', os.environ.get('TDA_IRIS_INSTANCE', 'IRIS'),
         '-U', os.environ.get('TDA_IRIS_NAMESPACE', 'SC')],
        input='\n'.join(commands) + '\n', text=True, capture_output=True, timeout=120)
    lines = [line[line.index('AUDIT'):].strip() for line in result.stdout.splitlines() if 'AUDIT' in line]
    print('\n'.join(lines))
    if result.returncode or len(lines) != len(checks) or any('AUDIT_ERROR|' in line for line in lines):
        print(result.stderr, file=sys.stderr)
        return 2
    return 1 if any(int(line.rsplit('|', 1)[1]) for line in lines) else 0


if __name__ == '__main__':
    sys.exit(main())
