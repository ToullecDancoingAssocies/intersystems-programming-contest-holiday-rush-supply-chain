# TDA structure inventory - task 1.2

## Scope and method

On 19 December 2026, the column definitions in the repository were compared with `INFORMATION_SCHEMA.COLUMNS` in namespace `SC` of the local IRIS container. The comparison covers table and column names, data types, declared nullability, explicit `VARCHAR` lengths, and explicit `NUMERIC` precision and scale. The table list was also checked for `TDA%` names. This is a read-only schema comparison; it does not prove that tables contain data, that workflows are implemented, or that every constraint, index, default, relationship or runtime behavior matches.

The active model files examined were `TDA-create-unit-of-measure.sql`, `TDA-create-humidity-policy.sql`, `TDA-create-component-substitution.sql`, `TDA-custom-tables.sql`, `TDA-simulation-tables.sql` and `TDA-warehouse-settings.sql`. They are the files consumed by `tests/TDA-TestCreateModels.py`. The separate `TDA-warehouse-cost-design.sql` is an undeployed design draft and is not part of that model loader.

## Active model compared with IRIS

The initial comparison covered **39 tables** declared by the six active model files; all existed in the inspected instance and their compared columns matched. `TDAInventoryBlock` was subsequently added for environmental and expiration blocks, bringing the active model to 40 tables. Its columns and constraints were checked through the model setup and real integration tests. No general claim is made here about later schema changes.

After the addition, the instance contains **32 tables whose names begin with `TDA`**, all represented in the active model definitions. The other eight tables in the 40 are the project extensions `UnitOfMeasure`, `HumidityPolicy`, `HumidityReading`, `StockReservation`, `InventoryLoss`, `PreparationCapacity`, `ComponentSubstitution` and `ShipmentCostObservation`. Their location in `SC_Data` does not make them native SCO tables. The previously documented obsolete `TDASimRequest` was not present in the earlier `SC_Data` table list; no conclusion is made about when or how it disappeared.

The 32 `TDA` tables are grouped as follows:

| Area | Tables present in IRIS |
| --- | --- |
| Areas and inventory | `TDAWarehouseArea`, `TDAStorageCell`, `TDACellInventory`, `TDAStockMovement` |
| Receiving references and records | `TDAReceiptStatus`, `TDAItemCondition`, `TDAReceiptReason`, `TDAGoodsReceipt`, `TDAGoodsReceiptLine` |
| Environment and control | `TDAEnvironmentReading`, `TDAItemEnvironmentPolicy`, `TDAControlCommand`, `TDAControlResult` |
| Pickup and delivery | `TDAPickupRequest`, `TDAPickupRequestLine`, `TDAPickupEvent`, `TDADeliveryNote`, `TDADeliveryNoteLine` |
| Simulation and operational requests | `TDAOperationalRequest`, `TDASimulationRun`, `TDASimulationEvent`, `TDAGameRun`, `TDAGameOrder` |
| Forecast and history | `TDAForecastDecision`, `TDAForecastLine`, `TDAHistoryWeek`, `TDAHistoryDemand`, `TDAHistoryStock` |
| Configuration, alerts and blocks | `TDAWarehouseSetting`, `TDAAlert`, `TDAReservationControl`, `TDAInventoryBlock` |

The previous [integrity review](TDA-SCO-integrity-review.md) found primary keys but no declared foreign keys for the `TDA*` tables then inspected. The subsequently added `TDAInventoryBlock` has an enforced foreign key to environmental readings; its inventory reference is validated in application logic because IRIS rejected the attempted foreign key to the native SCO inventory UID. Having matching columns does not mean that all parent-child references or game rules are enforced. The model loader uses `CREATE TABLE IF NOT EXISTS`, which does not upgrade existing columns; its setup now checks and adds the named block constraints when missing, failing if incompatible data prevents this.

The [game structure review](TDA-game-structure.md) explains how the existing run and order tables are used, identifies unmatched historical test links, and defines the design direction for simulation events.

## Warehouse cost draft: conflict and undeployed proposals

At the initial inspection, all 22 names in the separate draft were absent: `TDASetting`, `TDATeam`, `TDAEmployee`, `TDAEmployeeTeam`, `TDAShiftPlan`, `TDAAttendance`, `TDAWorkPolicy`, `TDAFatigueState`, `TDATaskRate`, `TDAWarehouseTask`, `TDATaskWork`, `TDAInboundUnit`, `TDAPackage`, `TDAPackageContent`, `TDAHandlingEvent`, `TDAStoragePeriod`, `TDACarrierPolicy`, `TDAPickupBatch`, `TDAPickupBatchPackage`, `TDACostRate`, `TDACostEntry` and `TDACostAllocation`. Since then, `TDAEmployee` and `TDAAttendance` have been deployed from the active model with definitions that differ from this older draft. `TDAEmployeeShift` was also added. The remaining draft must not be executed against these tables.

Their absence is expected for a design draft; it is not evidence that all 22 should be created. First check whether existing SCO objects can meet the demonstrator's needs, in accordance with the chosen SCO-first approach.

The draft previously contained a conflicting **`TDAAlert`** definition. It has been removed in favor of the existing definition in `TDA-simulation-tables.sql` and the existing alert-polling API. No live table or alert data was changed for this alignment. The current alert table does not provide the draft's proposed run or business-date filters; those capabilities remain unimplemented. The remaining draft must not be executed as-is or treated as a migration.

The draft also predates some staffing decisions, including individually chosen overtime and priority per team. Its presence does not implement staff, task scheduling, inventory traceability, pickup processing, costs or profitability.

## Follow-up

- Design any required run-specific or business-date alert filtering before implementing those capabilities.
- Check existing SCO tables first for each remaining business need, and implement or validate only the smallest required extensions.
- Address application integrity checks separately, including references whose SCO foreign keys have `NoCheck=1`.
- Continue work on game configuration, staffing, stock and cell mapping, receiving, preparation and physical pickup. Existing structures and the current alert poll do not constitute a complete game workflow.
