# Game, order and event structures - task 1.3

## Scope

This document clarifies the existing game structures and the chosen design direction. The code and the local `SC` instance were examined on 19 December 2026. This design does not itself change the schema, establish foreign keys, implement an event scheduler or complete the warehouse workflow.

## Existing behavior

1. A `.game` JSON file describes a game, its real duration, the real time corresponding to a simulated hour, and timed customer-order or indoor-environment-reading events. The file is read by `TDA-SimulationEngine.py`, which also checks expiration at game start and each simulated midnight.
2. `POST /game-runs` creates `SC_Data.TDAGameRun` with a run ID, the game file's ID, `StartedEpoch`, `DurationSeconds` and `HourSeconds`. `StartedEpoch` is the server's real Unix timestamp; `HourSeconds` is the number of real seconds per simulated hour. The API does not currently store a separate run status or a configuration snapshot.
3. The engine schedules order submissions from `sendStep` using its monotonic clock, adjusted to the server's returned start time. Steps represent simulated hours from the start. It currently submits the events sequentially from its local process; the schedule is not saved to an IRIS event queue.
4. `POST /game-runs/{runId}/orders` creates a real SCO `SalesOrder` and its `SalesOrderLine` records, then inserts `TDAGameOrder` and reconciles aggregate reservations in the same transaction. The sales order remains the business order. `TDAGameOrder.ID` is assigned the same value as `SalesOrder.uid`; `RunID` identifies the game and `EventID` the event from the file. The link is established by the application, not by declared database foreign keys.
5. `TDAGameOrder.Payload` stores the submitted event JSON. `PickupEpoch` and `PickupBy` record the current operator confirmation used for scoring. That confirmation does not yet execute physical stock exit, create a shipment or automatically reconcile reservations. It must not be interpreted as a complete operational delivery workflow.
6. `TDASimulationRun` and `TDASimulationEvent` exist in the active model. The environment API now records processed reading events and pending inspection events in `TDASimulationEvent`; no worker executes the pending inspections. The engine schedules its local events in memory, not from a persistent IRIS queue. `TDASimulationRun` is not used to start games.

The engine calculates the simulated order dates from the server's start timestamp and the event steps. The persisted start is real time; simulated time is derived, not stored as an independently advancing clock. The current score uses the real pickup timestamp and the configured speed. Time-zone conventions, changes to the system clock, restart and recovery behavior need explicit treatment before relying on these timestamps for a complete simulation.

## Local data check

The inspected instance contained eight `TDAGameRun` rows, eight `TDAGameOrder` rows, no `TDASimulationRun` rows and no `TDASimulationEvent` rows. All eight game-order links referenced an existing game run; four did not have a matching `SalesOrder.uid`. Earlier notes describe test orders created before the implementation began creating SCO sales orders, but their provenance was not verified individually. These are observations at the time of the check, not permanent counts. No test data was deleted or altered.

## Design roles

Use **`TDAGameRun` as the single authoritative game-run record**, since the current engine and API already use it. It represents an execution of a `.game` scenario and owns its clock configuration. The [per-run settings design](TDA-game-settings-design.md) specifies a configuration snapshot; it is not implemented. Extend or associate the data needed for run lifecycle when those features are implemented. Avoid introducing a second run identity for the same game.

Keep the SCO `SalesOrder` and `SalesOrderLine` as the authoritative business order and lines. Use `TDAGameOrder` to relate an event and a game to the SCO order and to support game scoring. Do not copy a second independent order into simulation tables. Explicitly validate and enforce the required run and order links when designing constraints, while accounting for the existing unmatched test links without silently deleting or migrating them.

Use the existing `TDASimulationEvent` structure as the starting point for scheduling and processing simulation events, with its `RunID` referring to the authoritative `TDAGameRun.ID`. Its fields and status transitions require detailed design before use: at minimum, the game/event identity, event type, simulated due time, processing state, payload or business reference, and retry/idempotency behavior must be defined. A persisted event does not itself execute a supplier, carrier or customer workflow. Evaluate existing SCO event or milestone tables for each business event; do not duplicate business data merely because this event structure exists.

`TDASimulationRun` is an unused overlapping run structure. Do not begin writing a parallel run record to it without a defined purpose and relationship to `TDAGameRun`. Its retention, migration or removal requires a later schema decision; this review does not modify or delete it.

```text
.game scenario -- starts --> TDAGameRun (one actual game execution)
                                  |
                                  +--> TDAGameOrder -- same ID --> SCO SalesOrder --> SCO SalesOrderLine
                                  |
                                  +--> TDASimulationEvent readings and pending inspections
```

## Boundaries for implementation

- An event identifier must be unique within a run, and repeated delivery must not create duplicate business orders or side effects. The current application checks `(RunID, EventID)` and derives the order ID deterministically, but the inspected schema has no declared unique constraint on that pair and concurrent behavior has not been verified.
- Preserve the agreed global warehouse behavior: reservations include existing undelivered SCO orders as well as orders created during a game. A game ID must not silently exclude those existing orders from the reservation calculation.
- Separate scheduled, triggered, failed and completed events in the design, including what happens if the engine stops, restarts or reaches the game boundary. Current code does not persist this lifecycle.
- Record actual operational pickup and stock changes separately from the present scoring confirmation, and reconcile reservations when those changes occur. Partial pickup and order completion remain to be implemented.
- Specify real and simulated timestamps, run configuration, event ownership and authorization before adding tables or changing the REST contract. Existing `TDAGameOrder` links and payloads do not on their own establish referential or event integrity.
