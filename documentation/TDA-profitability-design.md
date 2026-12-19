# Revenue, costs and profitability - task 1.16

## Scope and current state

This document defines the information and accounting relationships needed for the demonstrator. It does not implement a general ledger, establish tax rules or calculate operational profitability. Package preparation, actual carrier pickup, attendance, time tracking and end-to-end costing remain unimplemented. Isolated functions in `TDA-WarehouseRules.py` calculate examples of wages and allocation; they do not persist events or prove that the operational workflow works. The game pickup confirmation is scoring-only and is not proof of actual delivery or revenue (task 39).

Prefer verified SCO sources: `SalesOrder` and `SalesOrderLine` hold sales values and currencies; `PurchaseOrder` and `PurchaseOrderLine` hold purchase values and currencies; `SalesShipment`, `SalesShipmentLine`, `ProductInventory` and `Carrier` provide candidate references to actual activity. Their fields and semantics must be validated for the intended use, especially partial assortment shipments. `ShippingCost`, `SalesShipment.shippingCost` and `ShipmentCostObservation` are candidates for different tariff or observed shipment amounts, not automatically separate costs to add together. The undeployed `TDACostRate`, `TDACostEntry` and `TDACostAllocation` draft is a starting point only; it has not been validated as a minimal SCO-first model.

Supplier price, currency and product-supplier weight are missing in part of the inspected reference data (task 40), and the storage rate has not been set. Preserve unknown inputs as unknown and show calculations as incomplete; never silently replace them with zero. Per-game settings snapshots are designed but not yet implemented.

## Authoritative sources and recognition

| Source or event | Intended treatment | Required information and limits |
| --- | --- | --- |
| Customer sale | Recognize revenue when each package is physically handed to the carrier, which counts as delivery in this demonstrator. A request or scoring confirmation alone is insufficient. | Link the package portions to the original sales lines and retain the agreed price and currency. Products have a fixed selling price regardless of customer or supplier. For a sold assortment split across packages, a component allocation and rounding rule still needs a decision; do not recognize the entire assortment price more than once. |
| Goods sold | Recognize the purchase cost of the physical quantities handed over. | Trace the specific source lot or physical portions and their supplier purchase price and currency. Retain the price actually used, rather than recalculating it from a later reference. |
| Goods lost | Recognize the full purchase value of irrecoverable goods once as a warehouse loss. | Link the loss event to actual goods and quantity. The same item cannot also contribute a sold-goods purchase cost. Historical fictional losses already reflected in initial stock must not be deducted or charged again merely because they are imported. |
| Employee pay | Count paid normal time, applicable overtime premium, paid absence and idle time once. | The initial normal wage is USD 8 per simulated hour; overtime above eight hours receives the initial 25% premium. Absence pays eight normal hours per scheduled working day but no unworked overtime. See the [attendance design](TDA-attendance-design.md). |
| Storage | Charge stored weight multiplied by configured USD/kg/simulated-hour rate and eligible elapsed time. | Charge from placement in storage through completion of outbound preparation, including closed days. Ready packages incur no further storage charge while waiting. Preserve actual weights, intervals, quantities and rate snapshots; how a lost or moved portion closes its interval needs explicit handling. |
| Carrier | Charge a visit only when the carrier actually arrives, including an empty visit. | Initial standard visit cost is USD 50; an oversized dedicated visit costs USD 75. A missed attempt with no arrival has no fee. See the [pickup design](TDA-pickup-design.md). |
| Repair | Repair uses paid employee time; no separate repair-material cost is charged. | The pay is already included in employee labor. Do not add a second repair labor charge to the warehouse total. |

Purchase price is fixed per product and supplier for the demonstrator. Purchasing goods is a source of valuation and is not, by itself, a second expense on top of the later sold-goods cost or loss. The timing of cash payments and any treatment of unsold inventory at the end of a reporting period remain to be defined; do not substitute a cash-flow report for the agreed profitability result.

## Allocation and reports

The source cost is recorded once. Allocation attributes that same cost to packages, employees or reporting views; an allocation is not a new warehouse expense. Every allocation references its source, basis, period and currency, and allocated amounts plus any explicit unallocated remainder must reconcile to the source. Never sum both source entries and their allocations in the same warehouse total.

- **Pickup:** distribute the actual standard visit fee among the packages collected on that visit in proportion to their weight. An empty visit remains a warehouse cost with no package allocation. Attribute an oversized dedicated fee entirely to the collected oversized package, or leave it at warehouse level if empty.
- **Package labor:** for the simulated week in which packages are delivered, relate all employee pay for that week, including paid idle time and paid absences, to the delivered kilograms in that week. Each package receives its proportional share by weight. If no kilograms are delivered, pay remains a warehouse cost and no per-kilogram division is performed. A package's attributed labor is not charged a second time for each underlying task or repair.
- **Storage and loss:** retain traceable source quantities, intervals and costs; the exact allocation of storage and losses to packages versus warehouse-only amounts must be resolved. Do not hide losses or allocate them twice.
- **Employee result:** for each week, month and year, distribute warehouse revenue and non-labor warehouse costs, including storage, transport and losses, in proportion to each employee's paid hours during the same period; subtract that employee's own pay once. Repair labor is already included in pay and must not also appear in shared non-labor costs. If total paid hours are zero, the employee allocation rule remains unresolved and the warehouse amount must remain visible.

Warehouse profit for a chosen period is recognized revenue minus recognized source costs for that period, including costs that could not be allocated. Package and employee results are attribution views; when allocations span reporting periods, their sums may not equal a single period's warehouse result without an explicit reconciliation. Define simulated local timezone, week boundary and close/reopen policy before implementation. Employee profitability is reported weekly, monthly and yearly; warehouse and package reporting must retain sufficient source dates to support the requested periods.

## Minimal data and integrity direction

Capture or link: game and stable event identity; simulated occurrence time and separate real audit time if needed; source sale line, physical goods and supplier purchase; package, actual pickup or loss; quantity and unit; fixed amount or rate and its currency; allocation basis and rule version. Preserve snapshots where later changes to reference prices, weights, rates or BOMs would otherwise rewrite a past game. Do not duplicate SCO orders or physical inventory as an independent authoritative ledger.

Record one source event and its effects atomically with the physical business event where possible. If a carrier callback or another service crosses transaction boundaries, use durable idempotency keys and recoverable states. Enforce referential, run, product, quantity, unit and currency consistency, and prevent a repeated pickup or loss from posting another cost or revenue. Define decimal precision, rounding and residual allocation; do not mix currencies or invent an exchange rate. Unknown values must remain visibly incomplete instead of producing false profit.

## Remaining decisions and validation

Before implementation resolve assortment price allocation, package grouping, missing initial inventory provenance and prices, storage closure for losses, allocation of storage/losses, period boundaries, currency conversion if required, rounding and zero-paid-hour behavior. Use existing tasks 20 and 40 for implementation and missing reference values. The SCO shipment and order fields must be verified for partial assortment deliveries, not assumed from their names.

Real IRIS and REST scenarios must reconcile a purchase, partial deliveries, mixed lots with different purchase prices, a lost item, an empty standard and oversized visit, paid idle time and absence, repair, storage across a weekend, a week with no deliveries, missing rates and retry after failure. Verify that source entries equal their allocations plus unallocated amounts and that the same pay, acquisition value, carrier fee and revenue are never counted twice.

Task 1.16 defines the model. Task 20 remains responsible for implementation, task 21 for profitability alerts and task 39 for the existing physical pickup defect. No schema, IRIS data or runtime behavior was changed by this review.


Accrued staff pay is now available from `GET /game-runs/{runId}/payroll` using the game's fixed wage and premium, recorded attendance and planned hours. It is not posted to a ledger or allocated to packages; total warehouse profitability remains unfinished.
