# SCO foreign keys and integrity review

## Scope and method

Reviewed on 19 December 2026 in namespace `SC`, using `INFORMATION_SCHEMA.KEY_COLUMN_USAGE`, `TABLE_CONSTRAINTS`, `REFERENTIAL_CONSTRAINTS`, `COLUMNS`, and `%Dictionary.CompiledForeignKey`. The scope is the SCO tables relevant to Sam's warehouse, including the candidate tables identified in the reverse inventory. This is a snapshot of the local demonstrator instance, not a claim about a canonical SCO installation. Existing custom tables in schema `SC_Data` are identified separately below.

For the listed keys, metadata reports `NO ACTION` for both update and delete, and reports the constraints as not deferrable. These declarations alone do not prove enforcement: the compiled IRIS dictionary also exposes `NoCheck`. In the tables below, **checked** means the compiled definition reports `NoCheck=0`; **not checked** means `NoCheck=1`. Only the two test cases described below were actually exercised; other keys were not individually tested.

Two invalid inserts were attempted in separate transactions and rolled back immediately. An inventory row referencing an unknown product was accepted (`SQLCODE 0`); its `productIdFK` has `NoCheck=1`. A sales order line referencing an unknown order was rejected (`SQLCODE -121`); its `salesOrderIdFK` has `NoCheck=0`. Both transactions were rolled back. This establishes that at least one declared SCO foreign key is not enforced on insert and that at least one other is enforced in this instance. It does not establish the behavior of every update, deletion, bulk import or object API.

## SCO foreign keys relevant to the warehouse

All target columns in this table are `uid` in `SC_Data`, except where stated. Each item lists a source column and its target table. Brackets give the compiled `NoCheck` value: `[0]` checked; `[1]` not checked.

| Source table | Declared foreign keys and targets |
| --- | --- |
| `BOM` | `itemId` → `Product` [1]; `parentItemId` → `Product` [1]; `productId` → `Product` [1]; `substituteFor` → `Product` [1]. |
| `Customer` | `primaryLocationId` → `Location` [0]; `shipToLocationId` → `Location` [0]. |
| `Supplier` | `primaryLocationId` → `Location` [0]. |
| `ProductInventory` | `productId` → `Product` [1]; `siteLocationId` → `Location` [1]. |
| `InventoryThreshold` | `productId` → `Product` [0]; `siteLocationId` → `Location` [0]. |
| `ProductSupplier` | `productId` → `Product` [1]; `supplierId` → `Supplier` [1]. |
| `SalesOrder` | `customerId` → `Customer` [1]; `shipToLocationId` → `Location` [1]. |
| `SalesOrderLine` | `salesOrderId` → `SalesOrder` [0]; `productId` → `Product` [1]; `shipToLocationId` → `Location` [1]. |
| `SalesShipment` | `carrierId` → `Carrier` [1]; `customerId` → `Customer` [1]; `originLocationId` → `Location` [1]; `destinationLocationId` → `Location` [1]; `parentShipmentId` → `SalesShipment` [1]. |
| `SalesShipmentLine` | `salesShipmentId` → `SalesShipment` [0]; `salesOrderLineId` → `SalesOrderLine` [1]; `productId` → `Product` [1]. |
| `PurchaseOrder` | `supplierId` → `Supplier` [1]; `shipToLocationId` → `Location` [1]. |
| `PurchaseOrderLine` | `purchaseOrderId` → `PurchaseOrder` [0]; `productId` → `Product` [1]; `shipToLocationId` → `Location` [1]. |
| `SupplyShipment` | `supplierId` → `Supplier` [1]; `carrierId` → `Carrier` [1]; `originLocationId` → `Location` [1]; `destinationLocationId` → `Location` [1]; `parentShipmentId` → `SupplyShipment` [1]. |
| `SupplyShipmentLine` | `supplyShipmentId` → `SupplyShipment` [0]; `purchaseOrderLineId` → `PurchaseOrderLine` [1]; `productId` → `Product` [1]. |
| `DemandPlan`, `SupplyPlan` | Each has `productId` → `Product` [1] and `locationId` → `Location` [1]. |
| `LeadtimeVariant` | `productId` → `Product` [1]; `facilityLocationId` → `Location` [1]. |
| `MfgOrder` | `productId` → `Product` [1]; `salesOrderId` → `SalesOrder` [1]; `workLocationId` → `Location` [1]. |
| `ProductionCapacity` | `productId` → `Product` [1]; `facilityId` → `Location` [1]. |
| `Milestone` | `milestoneLocationId` → `Location` [1]. |
| `RouteLeg` | `startLocationId` → `Location` [1]; `endLocationId` → `Location` [1]. |
| `ShippingCost` | `carrierId` → `Carrier` [1]; `productId` → `Product` [1]; `originLocationId` → `Location` [1]; `destinationLocationId` → `Location` [1]. |
| `SLA` | `productId` → `Product` [1]. |

No foreign key is listed in the inspected metadata for `Issue`, `SCException`, `ServiceSLA`, `ShipmentMilestone`, `ShipmentStop`, `ShipmentTracking` or `TrackingService`; their object or shipment reference fields therefore should not be assumed to have database-enforced referential integrity. `SalesShipmentLine.salesOrderId` and `SupplyShipmentLine.purchaseOrderId` also have no declared foreign key in the inspected metadata, although their respective line references are declared. Consistency between the order reference, the order line and the shipment remains an application responsibility.

## Primary keys, nullability and business constraints

The SCO tables listed above, together with `Product`, `Location`, `Carrier`, `Issue`, `SCException`, `ServiceSLA`, `ShipmentMilestone`, `ShipmentStop`, `ShipmentTracking` and `TrackingService`, expose `uid` as their SQL primary key. The separate `ID` column present on many SCO tables must not be confused with that key. The inspected constraints view listed no `CHECK` constraints anywhere in `SC_Data`; this observation does not rule out application validation, class validation, triggers, unique indexes or other mechanisms outside that view.

In `ProductInventory`, `uid`, `productId` and `siteLocationId` are non-null, but `quantity`, `quantityReserved`, `lotNumber` and `expirationDate` are nullable. In `SalesOrder` and `PurchaseOrder`, the customer or supplier reference and order status are nullable. In sales and purchase order lines, the order reference, product, quantity, unit and status are nullable. In shipment lines, the shipment reference, order-line reference, product and shipped quantity are nullable. Consequently, a foreign-key declaration does not make these relationships mandatory, and the schema does not by itself prove Sam's required positive quantities, valid status transitions, lot expiration or reconciliation rules.

The current reference data also demonstrates why declared relationships need investigation: seven `BOM.substituteFor` values are the literal `YES`, while no product with `uid='YES'` was found. The field has a declared product foreign key with `NoCheck=1`. The repository describes these flags as illustrative; do not treat them as explicit substitution targets.

## Project extensions in the same schema

The following are project extensions, not evidence of native SCO tables: `ComponentSubstitution`, `HumidityReading`, `InventoryLoss`, `PreparationCapacity`, `StockReservation`, `ShipmentCostObservation`, the `TDA*` tables, and the project's `UnitOfMeasure`. Their presence in `SC_Data` does not make them native. The compiled foreign keys from `ComponentSubstitution.UoMId`, `HumidityReading.unitOfMeasureId`, `InventoryLoss.unitOfMeasureId`, `PreparationCapacity.unitOfMeasureId`, and `StockReservation.unitOfMeasureId` to `UnitOfMeasure.ID` have `NoCheck=0`. `UnitOfMeasure.SIUnitId` also references `UnitOfMeasure.ID` with `NoCheck=0`; `UnitOfMeasure.Code` has a declared unique constraint.

At the time of this review, the previously examined `TDA*` tables had primary keys but no foreign keys listed in the inspected constraint metadata. For example, this includes links between receipt lines and receipts, storage cells and areas, game orders and runs, and alerts and products. The subsequently added `TDAInventoryBlock` is an exception: its `ReadingID` has an enforced foreign key to `TDAEnvironmentReading.ID`; an attempted foreign key from its `InventoryID` to native `ProductInventory.uid` was rejected by IRIS. `StockReservation` has only its unit-of-measure foreign key in this metadata; its order, line, product and location references are not declared foreign keys. These observations identify design work; they do not establish that altering native SCO classes is necessary.

## Consequences for the demonstrator

1. Validate referenced products, suppliers, customers and locations in the application whenever the relevant compiled foreign key is not checked. Validate non-null values, units, quantities and status transitions independently.
2. Check that shipment lines match the same product and sales or purchase order as their referenced order lines before using them to reconcile reservations or stock. The present metadata does not establish that cross-field invariant.
3. Keep reservation reconciliation transactional and protect it against concurrent updates. Verify the source records and error handling; a declared foreign key alone does not make the calculation safe.
4. Preserve the fixed demonstrator decision that every physical item needs an expiration date. A zero-quantity inventory row used solely to hold outstanding reservations is not a physical item and may legitimately have no lot or expiration date.
5. Before enabling or changing any SCO integrity constraint, inspect the existing data and assess compatibility; this review did not modify any SCO constraint or correct existing data.

The [business integrity design](TDA-business-integrity-design.md) consolidates the required application and database invariants across the warehouse workflows.

## Repeatable reference audit after deployment

`python tests/TDA-AuditScoReferences.py` reads the instance named by `TDA_IRIS_CONTAINER` (default `holiday-rush-iris-serveur`) and counts nonempty references with no target for 14 selected inventory, supplier, sales, purchasing, shipment and BOM links. It also checks four order and product comparisons between shipment lines and their referenced order lines when both values are present, plus eight checks for negative quantities and positive inventory with missing lot, expiration or storage date, unexpected site, unknown cell or unknown area. It does not modify data. A negative available balance (physical stock minus reservations) is allowed. Exit status 0 means all counts are zero; 1 means at least one inconsistency; 2 means the audit could not complete. On the main instance on 20 December, all 26 counts were zero. A temporary positive stock row with a missing lot and unknown cell was inserted in an isolated test instance; both checks detected it and the test row was deleted. Null and empty references, other fields, other business invariants and later changes require separate validation. In particular, `BOM.substituteFor` is deliberately excluded because the provided data uses `YES` as a flag; it is not evidence that the field is a product identifier in this demonstrator. Task 34 remains open.
