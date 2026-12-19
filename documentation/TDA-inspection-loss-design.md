# Inspections, repairs and losses - task 1.13

## Scope and current state

This document defines the intended workflow; it does not implement employee work, outcome draws, repairs or losses. The environmental API creates a block, alert and pending `ENVIRONMENT_INSPECTION` simulation event. The event is not automatically converted to a warehouse task and does not by itself inspect or release goods. A developer can create a task for it and the provisional scheduler can record work intervals, but completion does not yet execute the inspection or release goods. `TDA-WarehouseRules.py` contains a tested probability helper, but no workflow that draws or persists outcomes. See the [environment design](TDA-environment-blocks-design.md), [receiving design](TDA-receiving-design.md) and [work queue design](TDA-warehouse-task-design.md).

The application-owned `SC_Data.InventoryLoss` and `TDA.InventoryLoss` provide identifiers for the inventory, product, site and unit, quantity, occurrence time and reason. In the SQL definition only the unit reference is a declared foreign key. They do not alone capture a game, causal inspection, decision, price or idempotency key. Verify suitable native SCO capabilities and the deployed schema before extending them. Imported fictional loss events are already reflected in the initial stock snapshot: importing or replaying them must never deduct stock again.

## Environmental inspection and repair

1. The first out-of-range temperature or humidity reading blocks the affected inventory and creates an alert and pending inspection event. A reading outside both limits is one exposure for outcome purposes. A subsequent normal reading does not clear the block.
2. Convert the pending event into accountable inspection work, with the run, reading, source inventory and affected quantity. Prevent overlapping readings and retries from inspecting or deducting the same physical items twice. How a later distinct exposure affects goods already under inspection or repair must be defined before implementation; do not silently discard it.
3. Present employees perform inspection as priority work after finishing their current task. Work may be interrupted by shift end and resumed with recorded progress. The initial productivity is 10 kg per employee per simulated hour; concurrent present employees contribute their rates. Capture the game's configuration when snapshots exist, and do not invent a weight when it is missing.
4. For each discrete affected item, use one mutually exclusive outcome: initially 1% irrecoverable, 20% repairable and 79% good. Temperature and humidity use the same probabilities. Persist a stable outcome once, so retries, restarts and repairs do not redraw it. Validate units and define handling for fractional quantities before applying per-item probabilities; do not silently round them.
5. After inspection, record irrecoverable items as losses automatically. Repairable items already past expiration at the inspection decision are also automatically lost. Other repairable items remain blocked until the priority repair work is completed; good items need no repair. Successful inspection or repair may clear the environmental block for the corresponding quantity only. An independent expiration or other block still prevents availability.

Expiration is valid through its date. A missing expiration remains blocked and cannot be treated as a valid future date. For an expiration-only loss, Sam decides whether to confirm the loss; correcting a date clears only the applicable expiration block and never clears environmental quarantine. Exact behavior if expiration occurs during repair remains to be specified.

## Partial quantities and conservation

An SCO inventory row can represent many items, while its current environmental block covers the entire row. Mixed outcomes therefore require representing distinct physical portions, for example by splitting the inventory row after verifying SCO constraints and behavior. Preserve the existing product, real lot identifier, site, cell, expiration, unit and relevant valuation attributes; do not invent a new physical lot merely because a row was split. Move or reproduce applicable independent blocks and source-event references consistently for each portion. Preserve links and prevent orphan records, especially because `TDAInventoryBlock.InventoryID` has no enforced foreign key to `ProductInventory.uid`.

For each inspected quantity, the good, repairable and irrecoverable quantities must add up to the affected quantity. Splitting alone must not change total physical stock; a confirmed loss deducts only the lost quantity, exactly once. Reconcile product-level sold-and-undelivered reservations and shortage alerts after relevant changes, while keeping reservations global rather than assigning a separate reservation to a lot. Existing reconciliation and stock eligibility have known limitations; the completed workflow must validate them against placement and all active blocks.

## Receiving damage and accounting

Transport damage is a separate event from environmental exposure. Its initial probability is one item in fifty; transport damage alone is repairable, and repair precedes placement in storage. The existing receipt API only records pending receipts. It neither performs repairs nor places goods in stock. Sampling ownership and handling remain unresolved in task 41.

Use a stable operation identity and a transaction to associate each new loss with its cause, stock adjustment and accounting event. Prevent a retry from producing a second loss or stock deduction. Historical imported losses are not new deductions. Record the full acquisition value of each newly lost item once and account for repair through paid employee time without charging the same work twice. Supplier prices, currencies and weights are not fully configured (task 40); retain an explicit unresolved valuation rather than inventing zero. Link the authoritative purchase or valuation information and simulated timestamp; do not substitute server time for game time.

## Integrity and verification before implementation

- Define the game and source identity, state transitions, employee work, outcomes and loss audit using verified native SCO records and the smallest necessary extensions. Existing `InventoryLoss` alone does not establish those relationships.
- Protect concurrent readers and workers with appropriate locking and transactional idempotency; verify event, block and inventory references, per-run isolation and recovery after interruption.
- Test real IRIS and REST scenarios for both sensor types, simultaneous excursions, overlapping events, mixed outcomes within one lot, partial repair, expiration during inspection, both independent blocks, retries, concurrent workers and missing price or weight.
- Verify quantity conservation, global reservations, physical stock and costs before and after each loss. Verify that pre-existing imported losses do not change the snapshot.

Task 1.13 defines the model. Sam-confirmed expiration loss is now implemented and tested; environmental inspection and its automatic losses are not. Tasks 13, 15, 20 and 42 remain open for receiving, environmental inspection, valuation and clock validation.
