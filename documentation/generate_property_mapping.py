import csv
from pathlib import Path

root = Path(__file__).resolve().parent.parent
data = root / 'data'
output = root / 'models' / 'sco-property-mapping.csv'

common = {'ID': 'uid', 'id': 'uid'}
simple = {'Name': 'name', 'Type': 'type', 'Status': 'status'}
order = {'Status': 'orderStatus', 'PlacedDate': 'orderPlacedDate', 'ShipTo': 'shipToLocationId',
         'OrderValue': 'orderValue', 'ValueCurrency': 'orderCurrency', 'RequestShipDate': 'requestedShipDate',
         'RequestedDeliveryDate': 'requestedDeliveryDate', 'CommittedShipDate': 'committedShipDate',
         'CommittedDeliveryDate': 'committedDeliveryDate'}
line = {'lineNumber': 'lineNumber', 'ProductId': 'productId', 'Quantity': 'quantity',
        'UoM': 'unitOfMeasure', 'Status': 'status', 'Value': 'value', 'Currency': 'valueCurrency'}
shipment = {'Status': 'status', 'CarrierID': 'carrierId', 'OriginId': 'originLocationId',
            'DestinationId': 'destinationLocationId', 'ShipDate': 'actualShipDate',
            'ETA': 'estimatedTimeOfArrival', 'DeliveryDate': 'actualTimeOfArrival',
            'RequestedDeliveryDate': 'requestedTimeOfArrival', 'CommittedDeliveryDate': 'committedTimeOfArrival',
            'TransportMode': 'transportMode', 'LatestCoordinate': 'latestCoordinate'}
shipment_line = {'lineNumber': 'lineNumber', 'ProductId': 'productId', 'Quantity': 'quantityShipped', 'UoM': 'unitOfMeasure'}

mapping = {
    'products.csv': ('Product', {**simple, 'Brand': 'productBrand', 'Category': 'productCategory', 'Family': 'productFamily'}),
    'BOM.csv': ('BOM', {'bomid': 'uid', 'ProductId': 'productId', 'ItemId': 'itemId', 'Parent Item Id': 'parentItemId', 'Quantity': 'quantity', 'Unit of Measure': 'unitOfMeasure', 'Is Alternate': 'isAlternate', 'SubstituteFor': 'substituteFor'}),
    'customers.csv': ('Customer', {**simple, 'PrimaryLocation': 'primaryLocationId'}),
    'suppliers.csv': ('Supplier', {**simple, 'PrimaryLocation': 'primaryLocationId'}),
    'carriers.csv': ('Carrier', simple),
    'locations.csv': ('Location', {**simple, 'Street': 'street', 'City': 'city', 'State': 'stateProvince', 'Country': 'country', 'Zip': 'postalCode', 'Coordinates': 'coordinates'}),
    'productInventory.csv': ('ProductInventory', {'LocationId': 'siteLocationId', 'ProductId': 'productId', 'Quantity': 'quantity', 'UoM': 'quantityUom', 'ExpirationDate': 'expirationDate'}),
    'inventoryThresholds.csv': ('InventoryThreshold', {'LocationId': 'siteLocationId', 'ProductId': 'productId', 'LowerThreshold': 'quantityLowerThreshold', 'UpperThreshold': 'quantityUpperThreshold'}),
    'demandPlan.csv': ('DemandPlan', {'Product': 'productId', 'Location': 'locationId', 'StartDate': 'startDate', 'PeriodLength': 'timeFrameDays', 'Quantity': 'quantity', 'QuantityUOM': 'quantityUom'}),
    'purchaseOrders.csv': ('PurchaseOrder', {**order, 'SupplierId': 'supplierId'}),
    'salesOrders.csv': ('SalesOrder', {**order, 'CustomerId': 'customerId'}),
    'purchaseOrderLines.csv': ('PurchaseOrderLine', {**line, 'OrderId': 'purchaseOrderId'}),
    'salesOrderLines.csv': ('SalesOrderLine', {**line, 'OrderId': 'salesOrderId'}),
    'supplyShipments.csv': ('SupplyShipment', {**shipment, 'SupplierId': 'supplierId'}),
    'salesShipments.csv': ('SalesShipment', {**shipment, 'CustomerId': 'customerId'}),
    'supplyShipmentLines.csv': ('SupplyShipmentLine', {**shipment_line, 'ShipmentId': 'supplyShipmentId', 'OrderId': 'purchaseOrderId', 'OrderLineId': 'purchaseOrderLineId', 'OrderLineNumber': 'purchaseOrderLineNumber'}),
    'salesShipmentLines.csv': ('SalesShipmentLine', {**shipment_line, 'ShipmentId': 'salesShipmentId', 'OrderId': 'salesOrderId', 'OrderLineId': 'salesOrderLineId', 'OrderLineNumber': 'salesOrderLineNumber'}),
    'productSupplier.csv': ('ProductSupplier', {'ProductId': 'productId', 'SupplierId': 'supplierId', 'LeadTime': 'leadTime', 'LeadTimeUoM': 'leadTimeUnit'}),
}

with output.open('x', encoding='utf-8', newline='') as file:
    writer = csv.writer(file)
    writer.writerow(['CSV file', 'CSV column', 'Schema name', 'Table name', 'Field name'])
    for path in sorted(data.glob('*.csv'), key=lambda p: p.name.lower()):
        with path.open(encoding='utf-8-sig', newline='') as source:
            columns = next(csv.reader(source))
        table, fields = mapping.get(path.name, ('', {}))
        for column in columns:
            field = fields.get(column, common.get(column, '') if table else '')
            writer.writerow([f'data/{path.name}', column, 'SC_Data' if table else '', table, field])
