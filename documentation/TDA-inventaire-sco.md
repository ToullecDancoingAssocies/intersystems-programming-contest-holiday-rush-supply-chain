# SCO inventory for the demonstrator - task 1.1

Reviewed on 19 December 2026 in namespace `SC` of the `holiday-rush-iris-serveur` container. The inventory covers the principal SCO tables and properties used or considered for Sam's warehouse. It does not claim that a field implements a workflow or that every SCO capability has been audited. Reuse SCO tables and properties wherever suitable and keep TDA extensions to the minimum needed for the demonstrator.

The companion [foreign-key and integrity review](TDA-SCO-integrity-review.md) records the source and target columns, compiled `NoCheck` settings, nullability and transactional checks. A declared foreign key is not necessarily enforced: in this instance, the `ProductInventory` foreign keys are compiled with `NoCheck=1`.

| Warehouse need | SCO tables and useful properties | Implications and open points |
| --- | --- | --- |
| Products | `Product`: `uid`, `name`, `defaultUom`, `shelfLife`, `standardCost`, `costCurrency`, `status`. | Product shelf life and standard cost are not automatically the expiration date or purchase price of a received lot. |
| Suppliers and prices | `Supplier`: `uid`, `name`, `primaryLocationId`; `ProductSupplier`: `productId`, `supplierId`, `unitPrice`, `currency`, `unitOfMeasure`, `leadTime`, `leadTimeUnit`, effective dates. | Determine how to retain the price actually applied to a purchase or receipt. |
| Customers | `Customer`: `uid`, `name`, `primaryLocationId`, `shipToLocationId`, `status`. | Location references exist; see the integrity review for their compiled checks. |
| Locations | `Location`: `uid`, `name`, `type`, `status`. | The mapping of storage areas A and B and the meaning of `ProductInventory.locationNumber` remain to be verified. |
| Inventory and lots | `ProductInventory`: `uid`, `productId`, `siteLocationId`, `locationNumber`, `lotNumber`, `expirationDate`, `storageDate`, `quantity`, `quantityUom`, `quantityReserved`, `quantityReservedUom`, `status`, `inventoryValue`, `valueCurrency`. | Lot, expiration, quantity and reserved quantity are nullable. Product and site foreign keys are declared with `NoCheck=1`; validate references and game rules in the application. |
| Reservations | `ProductInventory.quantityReserved` and `quantityReservedUom`. | Reservations are aggregate outstanding sold quantities per physical product, including assortment components. They may exceed physical stock and are not linked to individual orders or lots. Reconciliation currently places the product total on one inventory row; see the flow guide for its limitations. |
| Inventory thresholds | `InventoryThreshold`: `productId`, `siteLocationId`, `quantityLowerThreshold`, `quantityUpperThreshold`, `quantityUom`, `safetyStock`, `expectedLeadTime`. | Threshold fields do not by themselves implement periodic monitoring or aggregation across A and B. |
| Assortment BOM | `BOM`: `productId`, `itemId`, `parentItemId`, `quantity`, `unitOfMeasure`, `isAlternate`, `substituteFor`, effective dates. | The sales shortcut is expanded to physical components. Alternate associations and their sample data need validation; see the integrity review. |
| Customer orders | `SalesOrder` and `SalesOrderLine`: customer, locations, dates, status, products, quantities, units and values. | Game order creation reconciles aggregate reservations; preparation, actual pickup and physical stock exit are not yet integrated. |
| Supplier orders | `PurchaseOrder` and `PurchaseOrderLine`: supplier, `orderPlacedDate`, requested dates, status, products, quantities, units and values. | Scheduling and supplier notification are not supplied automatically by the presence of these fields. |
| Inbound deliveries | `SupplyShipment` and `SupplyShipmentLine`: supplier, carrier, dates, status, weight, cost, products, shipped quantities, order and order-line references. | Assess these fields for receiving and inspection before adding structures. |
| Outbound deliveries | `SalesShipment` and `SalesShipmentLine`: carrier, customer, dates, status, weight, cost, products, shipped quantities, order and order-line references. | Assess how a shipment relates to a package or pickup. |
| Carrier | `Carrier`: `uid`, `name`, `status`, `type`. | These fields do not themselves implement availability, capacity or visit simulation. |

## Existing extension and reservation discovery

`SC_Data.StockReservation` is a project extension, not a native SCO table. It includes order, order line, product, location, quantity, unit, time and status, but no explicit `ProductInventory` or lot reference. Its only declared foreign key in the inspected metadata is the unit of measure. The chosen rule does not require a separate reservation-to-order link.

A schema-wide column-name search for `RESERV`, `LOT` and `INVENTORY` found the `ProductInventory` fields and project extensions, with no other explicit connection identified by these names. A name search does not prove that no alternative native representation or SCO application mechanism exists.

## Reverse inventory: additional SCO tables

The table list and relevant column definitions were examined in IRIS; text references were searched in `src/`, `models/` and `tests/`. No direct application access found by this search does not prove the absence of data, dynamic access or use inside SCO. A mapping or import test does not by itself establish use in the game engine. The user wants all of these candidate tables considered for use in the demonstrator; their precise roles and compatibility must be established before implementation.

| SCO table | Possible warehouse role and current evidence |
| --- | --- |
| `Issue` | Potential stock, humidity, expiration or delivery issue with affected object, severity, status and resolution. Listed in proposed use cases; current alert polling uses the project `TDAAlert` table. Compare their roles. |
| `DemandPlan` | Product and location demand forecasts by period. An import mapping exists; current Sam forecasts also use TDA tables. A demand forecast is not automatically a scheduled purchase. |
| `SupplyPlan` | Product and location supply plan by period. No dedicated import file or direct application use identified; compare with Sam's decisions and purchase orders. |
| `ShippingCost` | Carrier, route, product, unit, currency and effective-date tariffs. Compare with per-visit fees and `SalesShipment.shippingCost`, which may represent the actual charge. |
| `Milestone` | Dated status and ownership of a step associated with an object. Assess for receiving, preparation and pickup; its fields do not prove support for employee assignment or task progress. |
| `SCException` | Exception, reason, action and associated object. The inspected columns do not include the status and close time fields of `Issue`; do not assume interchangeability. |
| `ShipmentMilestone`, `ShipmentStop` | Shipment milestones, stops, locations and schedules. Compare with pickup events; the demonstrator treats pickup as delivery and does not simulate a separate route. |
| `LeadtimeVariant` | Mean and standard deviation by product, site, period and unit. Could inform supplier variations, but the inspected columns have no supplier identifier. |
| `ProductionCapacity`, `MfgOrder` | Production capacity and manufacturing or assembly orders. Compare carefully with assortment preparation; employee-level hourly work is not established by these columns. |
| `SLA`, `ServiceSLA` | Service terms, limits and durations. Their relationship to game rules and scoring requires validation. |
| `RouteLeg` | Transport leg, origin, destination, duration and cost. Route planning is outside the present demonstrator scope; find a coherent role before use. |

The [warehouse stock design](TDA-warehouse-stock-design.md) defines a proposed SCO-first convention for areas and cells and records the user-authorized generation of missing fictional cell, lot and date values in the local starting stock. The [supplier order design](TDA-supplier-order-design.md) maps purchasing and supplier scheduling to existing SCO structures. Remaining work includes verifying the cell convention against native SCO use, verifying units and indexes as needed, and reconciling reservations when physical pickup occurs. The lot API permits goods through their expiration day; equal-expiration ties use storage date and return 409 if any tied date is missing. Field presence and the initial inventory do not prove that any complete warehouse workflow is implemented.
