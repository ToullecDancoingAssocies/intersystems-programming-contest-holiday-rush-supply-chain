# Warehouse stock, lots and cells - task 1.5

## Scope and observed state

This document defines the intended relationship between SCO inventory and the demonstrator's storage cells. It does not deploy a stock-placement workflow or alter the existing inventory. The local `SC` instance was inspected on 19 December 2026; counts below are a snapshot and include test data.

- `TDAWarehouseArea` and `TDAStorageCell` contain the three areas `A`, `B` and `SAMPLE`, each with 100 logical cells. Cells have no physical size or capacity in the game.
- `ProductInventory` contained 153 rows, all at the SCO site `LOC-WARE-001` (CrunchCo Distribution Center). None had `locationNumber` populated. `TDACellInventory` and `TDAStockMovement` contained no rows.
- Of the physical inventory rows with positive quantity, 151 had no `lotNumber` and 22 had no expiration date. These counts do not imply that every missing lot or expiration refers to a different row. No inventory quantity was null or negative in this check.
- The SCO class describes `siteLocationId` as the associated site location and `locationNumber` only as a location number. The latter is a nullable `VARCHAR(128)`; its full SCO business semantics were not established by the class description.
- In a rolled-back SQL test, the zero-quantity test inventory row accepted `A-001` in `locationNumber`; the original empty value was confirmed after rollback. This proves that the value fits and is accepted by that SQL update, not that every native SCO workflow interprets it as a warehouse cell.

## Design direction: SCO stock is authoritative

Use the existing SCO `ProductInventory` as the authoritative quantity and lot record. The selected demonstrator convention is to keep the warehouse in `siteLocationId` and store the logical cell identifier, such as `A-001`, in `locationNumber`. The existing `TDAStorageCell` and `TDAWarehouseArea` tables define the permitted cells and their areas. The application must validate that a populated cell ID exists and belongs to the intended warehouse area; the database does not currently enforce this relationship.

This convention deliberately uses an existing SCO field and does not require `TDACellInventory` as a second stock ledger. Before making it operational, verify that this use of `locationNumber` is compatible with every native SCO workflow and integration used by the demonstrator. If a native constraint conflicts, revisit the mapping rather than silently maintaining two contradictory stock quantities. Existing TDA structures are not dropped or migrated by this design.

### Local implementation review, 20 December 2026

The compiled dictionary in the demonstrator reports `locationNumber` as `%Library.String` with description `location number` in both `SC.Core.Data.ProductInventory` and `SC.Data.ProductInventory`. This confirms the field and its type, but does not define whether native SCO uses it as a warehouse bin, whether other SCO services assign values to it, or whether the field is reserved for another convention. A search of the project sources establishes these **TDA application** uses:

- Initial setup assigns A/B cell IDs to positive inventory; conversion of initial assortment stock preserves its site and cell on physical component rows.
- Receipt and inspection use the SAMPLE area; putaway moves sample rows into A/B. The receipt workflow inserts physical rows in `ProductInventory`, rather than maintaining a second stock quantity.
- Stock overview, reservation availability, FEFO selection, preparation, carrier handover and storage calculations identify A/B inventory through the cell table. Environmental readings select affected stock by A/B area.
- Zero-quantity rows used to hold global reservations need not have a cell. Environmental and expiration blocks are separate from the cell itself.

These are source-code observations, complemented by the isolated REST/SQL workflow tests and the read-only inventory audit documented in `TDA-SCO-integrity-review.md`. They do not establish interoperability with every native SCO UI, production, import, optimization, or future version. The canonical external SCO instance was not accessed. Task 37 remains open until the native contract is verified against authoritative documentation or relevant native workflows are independently exercised; do not describe the field's universal SCO meaning as confirmed.

One physical inventory row represents a product, lot, site and cell combination. A cell can hold multiple products or lots; there is no capacity calculation. If part of a lot moves to another cell, represent the quantities in separate SCO inventory rows with unique `uid` values and preserved product, lot, unit and expiration information. Do not invent a new lot merely because an existing lot is split. The treatment of the `storageDate` for a moved portion and the validation of lot identity remain to be specified in the movement workflow.

`TDAStockMovement` is an existing candidate for the audit of physical moves, not a second source of current quantity. Before implementing it, check whether a suitable native SCO movement or event object covers the need. A movement must record enough information to identify the affected inventory and lot; the current TDA table does not yet include an inventory or lot reference. Receipt, movement and outbound updates must be transactional and conserve physical quantities, including failures and retries.

## Availability and reservations

For each product, the physical quantity available to fulfill orders is derived from eligible inventory in storage areas A and B. The sample area is not included in the global A+B stockout calculation. Goods awaiting receipt approval, placement, repair or quarantine release, and expired goods, are excluded until their applicable blocks are cleared. Exact SCO status values and all transition rules require implementation and verification.

Reservations remain **global by physical product**: they equal sold quantities not yet delivered, including assortment components, and can exceed the physical stock. They are not tied to particular orders, cells or lots. Compute the warehouse balance as eligible A+B physical quantity minus the product's total reservation; a negative result triggers a replenishment alert. `quantityReserved` currently stores the aggregate on one inventory row per product, so its physical cell must not be interpreted as a reservation-to-lot or reservation-to-cell allocation.

The [reservation model](TDA-reservation-design.md) records the current reconciliation behavior and its remaining operational gaps. The [environment and inventory block design](TDA-environment-blocks-design.md) describes independent expiration and humidity blocks.

A zero-quantity `ProductInventory` row may hold a reservation when no physical stock row exists. It does not represent goods, does not require a fictitious lot or expiration date, and must not be counted as physical stock or assigned to a storage cell merely to hold the reservation. Negative **availability** is permitted; creating a negative physical quantity to represent an unfilled customer order is not required by this design.

## Transition and implementation boundaries

On 19 December 2026 the user authorized generating fictional values for missing initial stock data. `TDA.StockSetup.Apply("2026-12-19")` backed up the prior values and completed only missing fields on 151 positive-quantity SCO rows: 74 were assigned to A and 77 to B, 151 received fictional lot IDs and storage dates, and 22 received fictional expiration dates. Existing quantities and existing expiration dates were preserved. Generated expiry dates are 30 to 120 days after the reference date; generated storage dates precede both that date and any earlier existing expiration. Cells and dates are deterministic per inventory ID. A second run changed no fields. The initial backup is `external/dur/tda-stock-setup/before-45d8fab65eb14c709482428ce197643a.json` on this machine; `external/` is not versioned. Previously expired goods retain their dates and expiration blocks, and already communicated alerts are not deleted.

This operation prepares the observed local snapshot, not every future deployment. It does not validate native SCO semantics of `locationNumber` or create real supplier provenance. Fictional supplier data was populated subsequently as described below. Future unlocated inventory must not silently be treated as A or B. The lot API and reservation reconciler now exclude unlocated rows. Scheduled sensor tests that affect a whole area must run in an isolated instance now that A/B contain real demonstrator stock.

The current reservation reconciler assumes a single SCO site, counts only mapped A/B stock, and excludes active blocks and non-empty unverified statuses; it does not yet apply all receipt and placement rules. The lot-selection API permits items through their expiration day and excludes active blocks, and uses the earliest storage date for equal-expiration ties, returning 409 if any tied date is missing. Expiration still relies on the most recent check and supplied simulated date. Update and test receipt placement, movement, lot selection and actual pickup together before claiming that this model operates end to end.

The target validation must include split lots, two areas, sample exclusion, missing or blocked lots, nonnegative physical quantity, negative net availability, reservations on a zero-stock row, and concurrent changes. No such end-to-end test has yet been performed. Existing receiving, preparation and carrier workflows remain separate implementation tasks.


## Fictional supplier data and assortment conversion

On 19 December 2026 the user authorized fictional per-supplier prices, weights and initial-stock provenance. `TDA.DemoCommercialSetup.Apply()` backed up the prior values, filled missing SCO `ProductSupplier` prices in USD and units as EACH, and populated `TDAProductSupplierWeight` with fictional unit weights. `TDAInventoryProvenance` records the selected supplier association and the price and weight snapshot for each physical inventory row. These values are illustrative demonstrator data, not actual supplier specifications. Existing nonempty prices are not overwritten. The setup refuses ambiguous associations and unsupported units or currencies; its second run made no changes. The first local backup is `external/dur/tda-commercial-setup/before-6ba0b96146684df2bb7a30e4a0022db3.json`.

The user also decided that initial stock recorded against an assortment must be converted to its physical BOM components. `TDA.ConvertInitialAssortments.Apply()` transactionally converted ten positive assortment rows into 24 component inventory rows, using the same BOM expansion as customer orders. It retained each source row at zero quantity, assigned each component a fictional lot and supplier, copied the source cell and dates, recorded the parent in `SourceInventoryID`, and reconciled reservations. It refuses to convert a source with an active block instead of dropping the block. The plan and original source rows are in `external/dur/tda-assortment-conversion/before-b3f2e8f5fed84b70879b7373fd0720fb.json`; SQL verification checked every component against that plan. A second conversion made no changes. Both backups are local, durable and not versioned. Future assortments and incoming stock require their own operational workflow.

The two extension tables use primary keys; application code validates positive weights, nonnegative prices and references. IRIS rejected the attempted SQL CHECK syntax, so those validations are not database CHECK constraints. Each new game freezes supplier references, and new supplier orders preserve the applicable association, price, currency and weight in the order event. Automatic inbound work uses that snapshotted weight and, after control, repair and putaway, places the supported receipt in stock.
