# Warehouse reservation model - task 1.6

## Business meaning

A reservation is the quantity of a physical article sold to customers and not yet delivered. The sales site has already accepted the order; its sales rules are outside this demonstrator. Reservations are global by product, not linked to an individual order, lot or cell. They include existing undelivered SCO orders as well as orders received during the game.

An assortment is a sales shortcut. Keep it on the SCO sales order, but use its BOM to count the physical components the warehouse must prepare. For example, two assortments requiring one tree and ten ornaments each add two trees and twenty ornaments to outstanding demand. A separately ordered tree contributes one more tree. Alternative BOM entries are substitutions, not extra requirements.

For each product, the target values are:

```text
reserved = physical units sold but not yet handed to the carrier
available balance = eligible physical units in A and B - reserved
```

The sample area and goods not eligible for fulfillment are excluded from the A+B physical quantity. A negative available balance is valid and must alert Sam to replenish. For example, six trees physically present and ten sold but not delivered produce a reservation of ten and a balance of minus four. A customer order alone does not remove physical stock. The separate [warehouse stock design](TDA-warehouse-stock-design.md) covers cell mapping and the conditions under which inventory is eligible.

## SCO representation

Use the native `ProductInventory.quantityReserved` and `quantityReservedUom` fields. The sum of `quantityReserved` across the warehouse's inventory rows for a product represents its total outstanding demand; its value on one particular lot must not be interpreted as a lot-level allocation. The current implementation stores the aggregate on one inventory row and zero on the others. If the article has no inventory row, it creates a zero-physical-quantity row to hold the reservation; this row does not invent a physical lot or expiration date.

`SC_Data.StockReservation` is a project extension, not a native SCO table. The chosen rule does not require an individual reservation-to-order association, so do not use it as an additional reservation ledger. Existing records must not be silently deleted or counted again. The current next-lot API conservatively refuses products with rows in that extension; decide how to retire or reconcile this legacy behavior before relying on that API. The inspected instance contained zero rows in `StockReservation` at the time of this review, but other instances may differ.

Selecting actual goods for preparation remains a separate physical operation: use eligible lots in the agreed FEFO order and update physical stock only when the appropriate operational event occurs. The next-lot API now permits goods through their expiration day, and uses the earliest storage date for equal-expiration ties; a missing tied storage date yields 409.

## Current reconciliation

`POST /api/compass/v1/reservations/reconcile` recalculates reservations, and the game-order creation route invokes it within the order transaction. The current implementation:

1. Selects order lines whose order status is `Open` or `PartialShip`, including existing SCO orders, and subtracts quantities on shipment lines whose shipment is `Shipped` or `Delivered`.
2. Expands the remaining quantities through the current BOM, aggregates physical product requirements, updates native reserved quantities, and creates a zero-quantity row when necessary.
3. Creates a shortage alert when its computed balance is negative and the alert conditions are met. Changes are committed or rolled back together for the invoking transaction.

This is a partial implementation of the target, not a full inventory workflow. On the inspected instance, `PART-FIR` had 70 physical units and 133 reserved units. The count is a snapshot and includes existing imported and test orders. The instance had no sales orders with null status and no shipment lines with null order-line ID during this review; these checks do not prove all references or quantities are valid.

## Gaps to close before relying on the complete workflow

- **Pickup confirmation:** the scoring-only `TDAGameOrder.PickupEpoch` confirmation is not connected to physical stock exit or an SCO shipment. The reconciler now keeps such an open order in outstanding demand; a real REST and SQL test verified that confirmation alone does not release its reservation. Actual shipment, physical exit, reservation update and score still need to be connected under task 39.
- **Eligible stock:** the reconciler currently uses one SCO site and counts only stock mapped to A/B with no active block and no unverified non-empty SCO status. Sample and unlocated stock are excluded. The initial local stock has been assigned fictional cells, lots and missing dates; future receipts, all placement rules and native status semantics still require verification. Expiration depends on the latest check rather than an independently validated game clock.
- **Status and shipment integrity:** the current status filter does not establish how every possible SCO order state or cancellation should behave. The shipped-quantity calculation relies on order-line references and shipment statuses, but several SCO references are declared with `NoCheck=1`; validate line, product, order, unit and shipment consistency. A negative remainder caused by over-delivery currently raises an error rather than being silently accepted.
- **BOM and units:** only `EACH` is accepted by reconciliation. BOM effective dates and unit conversion are not applied. The model must preserve the components actually required by an order when substitutions or BOM changes are supported; a recomputation using a later BOM must not silently change a past sale.
- **Updates and concurrency:** game-order creation, explicit reconciliation, environmental readings, expiration checks and expiration-date updates invoke reconciliation. External SCO edits, receipts, repairs, actual pickup and other stock-changing events do not all trigger it. The `TDAReservationControl` row serializes cooperating reconciliation calls only; it does not automatically protect updates performed elsewhere. Concurrent initialization and updates from non-cooperating paths require validation.
- **Alert lifecycle:** the current alert is raised during reconciliation, not by independent continuous stock monitoring. The front reads pending alerts through `GET /alerts`, which marks them communicated and retains them; a response lost after commit may already be marked communicated.

Task 1.6 defines this model. Task 8 remains in progress for a complete reservation implementation, and task 17 remains in progress for complete A+B shortage detection. No inventory or alert data was changed for this review.

The [package design](TDA-package-design.md) describes how physical components and lots relate to sold order lines without changing the global reservation rule.


New game orders record their physical component requirements per sold sales-order line in `ORDER_COMPONENTS` events. Reservation reconciliation uses those frozen requirements, so subsequent BOM edits do not change a completed sale. For games created with the new `ORDER_COMPONENT_POLICY`, a missing snapshot is an error. Historical SCO and older game orders have no such snapshot and still use the current BOM, so their original requirements cannot be reconstructed with certainty. Tests verified the frozen quantity after a BOM change and the failure/recovery behavior when a snapshot is unavailable. Actual preparation and physical handover remain unfinished.
