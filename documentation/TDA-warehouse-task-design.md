# Warehouse work queue and team priorities - task 1.11

## Scope and current state

This document defines the intended queue, priority and progress model for the demonstrator. It does not create warehouse tasks, schedule employees or change inventory. The current `TDA-WarehouseRules.py` contains isolated progress calculations; the workforce, task queue and end-to-end scheduler are not implemented.

A name-based search of local `SC_Data` tables on 19 December 2026 found `Milestone`, `MfgOrder` and the sales and purchase order tables, but no table named for a task or work queue. SCO `Milestone` contains an associated object, owner, status, planned and actual times, but the inspected columns do not establish simultaneous employee assignments or progress in kilograms. This search does not prove that SCO has no other suitable capability. Evaluate native SCO objects before adding the smallest necessary extensions.

The undeployed `TDA-warehouse-cost-design.sql` proposes `TDAWarehouseTask` and `TDATaskWork`; neither is installed by the active model loader. Their fields and constraints need review before use. `TDASimulationEvent` is a candidate for scheduled simulation events, not an already implemented task scheduler. Do not equate an event, an SCO business order and the physical work required to process that order.

## Work and priority rules

- Receiving at the dock, placing goods in storage, repairing transport-damaged goods, checks triggered by a humidity alert, and outbound removal and preparation each consume employee time. The baseline is 10 kg per employee per simulated hour, using the game's fixed configuration once snapshots are implemented. The exact mapping of each business action to physical task boundaries and weights remains to be validated.
- Receiving and placement are separate operations. At the baseline, 10 kg consumes one employee-hour for receiving, another for storage and another for outbound removal and preparation; necessary repair or humidity inspection adds its own work. Do not count the same quantity twice within one operation.
- Incoming deliveries are handled in arrival order, and customer orders in order of receipt. Sam selects **reception-versus-preparation priority per team**, not per employee. If a team has no eligible work in its priority category, it takes eligible work in the other category. The second team follows the instruction Sam gives before leaving.
- Humidity inspection and any necessary repair have priority over ordinary work for both teams. Employees finish the active task before choosing a newly arrived priority task. Inspection precedes the associated repair. A shift ending or an employee becoming unavailable can interrupt work; a new task priority alone does not interrupt an active task.
- More than one present employee may work concurrently on the same task. Their rates add; two employees can process 10 kg in 30 minutes at the baseline. An absent employee contributes no throughput. Sam gives instructions and contributes no warehouse throughput.
- Persist the quantity already completed. If 6 kg of a 10 kg task are complete, 4 kg remain after a shift interruption or restart. When no employee is present, unfinished work waits; it does not progress unattended. Paid idle time remains labor cost, but does not create task progress.

The reservation is a global sold-and-undelivered quantity per product, including demand exceeding stock. It is not assigned to a specific order or lot. For a blocked order, alert Sam and keep the order pending. Later eligible work may proceed under the agreed queue and stock rules, but physical quantities being handled must not be used twice. Temporary task-level concurrency control must not be misrepresented as a separate persistent reservation-to-order ledger.

## Minimal model direction

1. **Work item:** identify the game, operation type, source business object and stable operation identity; retain creation and due/ordering information in simulated time, total kilograms, completed kilograms, and a status such as waiting, active, interrupted, blocked or complete. These labels describe design states and are not existing status values. Store or derive the reason a task is blocked. Link to the authoritative receipt, shipment, order or inventory object rather than copying the business order.
2. **Employee work interval:** associate an employee's presence and shift with a task and the simulated start and end of that employee's contribution. A task may have several concurrent contributors, but one employee cannot perform overlapping tasks. Preserve progress and paid-time accounting without creating a second independent inventory or salary ledger.
3. **Team instruction:** store the effective reception-versus-preparation priority for each team and game, including who issued it and its simulated effective time. This is separate from individual overtime instructions. Decide the minimum instruction history and whether an existing suitable SCO object can represent it before creating an extension.
4. **Operation dependency:** represent the prerequisite that must be completed before dependent work becomes eligible, such as inspection before a required repair and repair before storage. Accepted goods must not become available until placed in storage. Define how to handle partial work and mixed-condition deliveries without double-counting quantities.

`TDAWarehouseTask` already proposes a game, type, status, order or receipt-line reference, planned and completed kilograms, and timestamps. `TDATaskWork` proposes a task, employee and work interval. These are starting points only: the draft does not yet prove appropriate references for every task type, correct cross-run links, non-overlapping employee work, a per-team priority instruction or concurrency-safe progress. Do not deploy the draft as-is.

## Transaction and clock requirements

- Drive task creation, work intervals and completion from simulated game time, not the real server clock. Link each task to the authoritative run and use its fixed configuration when available.
- Use stable identities and transactional updates so retries do not duplicate tasks, employee assignments, work progress, stock movement or charges. Ensure parallel workers cannot each complete the same kilograms independently; total completed work cannot exceed the task's planned quantity.
- When employee availability or a shift changes, settle progress only up to the change, end the affected work interval and retain unfinished quantity. Resume only with employees actually present. Record assignment and completion consistently with the underlying business operation.
- Reconcile reservations and physical stock only at the correct operational events. The current scoring-only pickup confirmation does not perform physical stock exit and must not be used as evidence that warehouse work or delivery is complete.
- Define FIFO tie-breaking, task eligibility, mixed weights, work precision and rounding, changes to priorities, a game starting within a shift, and recovery after interruption before implementation. Do not silently substitute zero for missing weight or an unknown setting.

## Verification

Real IRIS and REST scenarios must cover two employees working concurrently, one leaving mid-task, no staff present, priority fallback, a humidity alert during active work, FIFO selection, a blocked order and later eligible work, duplicate events, partial receipts, and restart/retry without duplicated progress or stock movements. Verify paid idle time separately from productive task intervals. No complete end-to-end test has yet been performed.

Task 1.11 defines this model. Task 7 covers implementation and orchestration; tasks 4, 6, 9, 13 and 15 supply related staff, absence, order, receipt and humidity workflows. No IRIS data, schema or runtime behavior was changed by this review.
