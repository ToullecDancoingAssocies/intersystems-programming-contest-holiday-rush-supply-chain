"""Read-only inventory of unchecked SCO references in a local IRIS namespace."""
import argparse
import json
import os
import subprocess
import sys

# Static identifiers only: values are never interpolated from user input.
RELATIONS = (
    ('BOM','itemId','Product'), ('BOM','parentItemId','Product'),
    ('BOM','productId','Product'), ('BOM','substituteFor','Product'),
    ('ProductInventory','productId','Product'), ('ProductInventory','siteLocationId','Location'),
    ('ProductSupplier','productId','Product'), ('ProductSupplier','supplierId','Supplier'),
    ('SalesOrder','customerId','Customer'), ('SalesOrder','shipToLocationId','Location'),
    ('SalesOrderLine','productId','Product'), ('SalesOrderLine','shipToLocationId','Location'),
    ('SalesShipment','carrierId','Carrier'), ('SalesShipment','customerId','Customer'),
    ('SalesShipment','originLocationId','Location'), ('SalesShipment','destinationLocationId','Location'),
    ('SalesShipmentLine','salesOrderLineId','SalesOrderLine'), ('SalesShipmentLine','productId','Product'),
    ('PurchaseOrder','supplierId','Supplier'), ('PurchaseOrder','shipToLocationId','Location'),
    ('PurchaseOrderLine','productId','Product'), ('PurchaseOrderLine','shipToLocationId','Location'),
    ('SupplyShipment','supplierId','Supplier'), ('SupplyShipment','carrierId','Carrier'),
    ('SupplyShipmentLine','purchaseOrderLineId','PurchaseOrderLine'), ('SupplyShipmentLine','productId','Product'),
    ('DemandPlan','productId','Product'), ('DemandPlan','locationId','Location'),
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--container', default=os.environ.get('TDA_IRIS_CONTAINER', 'holiday-rush-iris-serveur'))
    parser.add_argument('--namespace', default=os.environ.get('TDA_IRIS_NAMESPACE', 'SC'))
    parser.add_argument('--fail-on-findings', action='store_true')
    args = parser.parse_args()
    commands = []
    for index, (source, column, target) in enumerate(RELATIONS):
        sql = ('SELECT COUNT(*) FROM SC_Data.' + source + ' s LEFT JOIN SC_Data.' + target +
               ' t ON t.uid=s.' + column + ' WHERE s.' + column + " IS NOT NULL AND s." + column + "<>'' AND t.uid IS NULL")
        commands.append('SET r=##class(%SQL.Statement).%ExecDirect(,"' + sql + '")')
        commands.append('IF r.%SQLCODE<0 WRITE "AUDIT_ERROR|' + str(index) + '|",r.%SQLCODE,"|",r.%Message,!')
        commands.append('IF r.%SQLCODE>=0 IF r.%Next() WRITE "AUDIT|' + str(index) + '|",r.%GetData(1),!')
    commands.append('HALT')
    process = subprocess.run(['docker','exec','-i',args.container,'iris','session',os.environ.get('TDA_IRIS_INSTANCE','IRIS'),'-U',args.namespace], input='\n'.join(commands)+'\n', text=True, capture_output=True, timeout=180)
    counts, errors = {}, []
    for line in process.stdout.splitlines():
        if line.startswith('AUDIT|'):
            _, index, count = line.split('|', 2)
            counts[int(index)] = int(count)
        elif line.startswith('AUDIT_ERROR|'):
            errors.append(line)
    if process.returncode or errors or len(counts) != len(RELATIONS):
        print(json.dumps({'error':'Audit did not complete', 'details':errors, 'relationsRead':len(counts)}), file=sys.stderr)
        return 2
    entries = [{'source':s+'.'+c, 'target':t+'.uid', 'missing':counts[i]} for i,(s,c,t) in enumerate(RELATIONS)]
    print(json.dumps({'container':args.container,'namespace':args.namespace,'readOnly':True,'relations':entries}, indent=2))
    return 1 if args.fail_on_findings and any(entry['missing'] for entry in entries) else 0


if __name__ == '__main__':
    sys.exit(main())
