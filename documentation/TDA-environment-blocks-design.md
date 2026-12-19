# Indoor environment and inventory blocks - task 1.12

## Scope and existing state

Monitor only simulated indoor temperature and humidity in storage areas A and B. The sample area is outside this monitoring scope. Sam's acceptable intervals are fictional per-product axioms for the demonstrator, not manufacturer specifications. The contest statement mentions a weather source; excluding outdoor weather remains a potential requirements difference, and this design does not add an outdoor weather feed.

Before implementation on 19 December 2026, the local `SC` instance had no rows in `TDAEnvironmentReading`, `TDAItemEnvironmentPolicy`, `HumidityPolicy`, `HumidityReading` or `TDAControlCommand`; twenty-two positive-quantity `ProductInventory` rows had no expiration date. Subsequent integration tests and a real game run created readings, policies, blocks and alerts. These observations are instance-specific, not proof about other deployments.

## Implemented portion

The authenticated API now provides `PUT` and `GET /environment-policies/{productId}`, `POST` and `GET /environment-readings`, `POST /inventory/expiration-check`, `PUT /inventory/{inventoryId}/expiration`, and `GET /inventory/{inventoryId}/blocks`. Consult the OpenAPI specification for request fields. Policy bounds are inclusive in this implementation. Policies are global and not yet snapshotted for a game. The existing general `TDA_API:USE` permission applies; a developer-only role is not yet enforced.

The game engine accepts scripted `environment_reading` events for A and B, as illustrated in `games/TDA-indoor-sensors.game`. It runs an expiration check at game start and at each simulated midnight. Sensor readings are scheduled only when the scenario supplies them; continuous sensor generation, device control, recovery after engine failure and configurable reading frequency remain unimplemented. Explicit REST callers supply simulated timestamps and dates; these are not yet verified against the authoritative current game clock.

For a reading, currently mapped physical inventory in the corresponding A or B cells is compared with its product policy. An out-of-range temperature or humidity creates an environmental block, an alert and a pending technical inspection event. A missing policy creates a separate conservative block and alert; a subsequent reading after a policy is configured clears only that missing-policy block. A return to normal conditions does not clear an exposure block. Idempotent reading IDs and out-of-order detection within a run and area are supported. Timestamps from different runs and simultaneous use of shared inventory still need a cross-run policy.

`TDAInventoryBlock` records independent current blocks per SCO inventory row and has a unique constraint on the inventory ID and block type. Its optional reading reference has an enforced foreign key to `TDAEnvironmentReading`. IRIS rejected an attempted SQL foreign key from `InventoryID` to the native `ProductInventory.uid` with SQLCODE -316; this link is therefore not database-enforced. The application obtains inventory IDs from SCO, but changes outside its locking protocol and orphan prevention still require attention. Expiration checks block physical rows with missing dates or dates earlier than the supplied simulated day; goods remain eligible through their expiration day. Changing an expiration date may clear its expiration block but does not clear an environmental block. The current lot-selection API and reservation reconciliation exclude active blocks and sample cells; unlocated inventory and other unverified SCO status semantics remain important limitations. The inspection event is pending only: employee work, outcome draws, repairs and losses are not yet executed.

Existing structures include:

| Structure | Current role and limitation |
| --- | --- |
| `TDAEnvironmentReading` | Area, observation time, temperature, humidity and source. Scripted readings are processed by the implemented API; continuous sensor generation is not implemented. |
| `TDAItemEnvironmentPolicy` | Product-specific temperature and humidity bounds, severity, exposure minutes and author. The implemented API selects one policy per product and evaluates the first out-of-range reading; per-run snapshots are not implemented. |
| `HumidityReading` and `HumidityPolicy` | Older application extensions for humidity readings and location/temperature-dependent thresholds. Their presence does not make them per-product rules or automatically reconcile them with the TDA item policies. |
| `ProductInventory` | SCO physical inventory with product, site, location number, lot, expiration and a single `status` field. The semantics of that status and its native SCO uses are not yet established. |
| `TDAControlCommand` and `TDAControlResult` | Proposed control request and result records; they do not prove that environmental correction is implemented. |
| `TDAAlert` | Application alerts can be returned to the front and marked communicated. Environmental excursion, missing-policy and expiration alerts are generated by the implemented checks. |

## Measurement and affected stock

For each simulated reading, record its area, simulated observation time, temperature, relative humidity and source. Determine the affected physical stock from its SCO inventory row, warehouse cell and area, using the [stock and cell design](TDA-warehouse-stock-design.md). Compare each product against its applicable Sam-defined policy. **The first reading outside the permitted interval triggers an alert and quarantine; no exposure delay is required.** The implemented bounds are inclusive; duplicate policies are rejected, and missing policies block affected inventory and generate alerts. Scheduled sensor frequency, stale-measurement policy and per-game policy snapshots remain to be defined.

A condition outside a product's configured interval must be visible to Sam and must be handled under the agreed quarantine and inspection workflow. Record which area, product, inventory/lot quantity, reading and rule caused the action, so repeated readings do not repeatedly deduct the same goods. **A temperature excursion and a humidity excursion follow the same inspection, repair and loss probabilities.** If both are outside limits in the same reading, handle the affected goods once rather than drawing two independent outcomes for the same exposure.

The initial inventory inspected before implementation had no cell assignments. On 19 December 2026 the user authorized fictional completion, and the 151 positive rows were assigned to A/B; see the [stock design](TDA-warehouse-stock-design.md). This is a local-instance snapshot. Future unlocated stock cannot be assigned an area by inference, and the native use of the cell field still requires validation.

## Independent inventory blocks

Expiration and humidity are **independent dimensions**, not a single mutually exclusive condition:

| Expiration block | Humidity block | Availability |
| --- | --- | --- |
| Clear | Clear | Potentially available if all other conditions, including placement in A/B, are satisfied. |
| Blocked | Clear | Unavailable until the expiration block is legitimately cleared or the goods are lost. |
| Clear | Blocked | Unavailable until the humidity inspection and any necessary repair have completed. |
| Blocked | Blocked | Unavailable; clearing either block alone does not clear the other. |

Represent both dimensions for each affected physical inventory quantity. The implementation uses `TDAInventoryBlock` without overwriting `ProductInventory.status`; it blocks a complete inventory row. Splitting SCO inventory rows when individual quantities from one lot have different inspection outcomes remains to be implemented. Preserve product, lot, location and quantity conservation. Native SCO status semantics and cross-run behavior still require verification.

All physical goods in the demonstrator require an expiration date. Goods remain eligible through their expiration date and are automatically blocked after that date, using the simulated game date. Notify Sam. Sam can update the date; if the new date has not passed, clear the expiration block only. Sam may instead confirm a partial or complete expiration loss through `POST /inventory/{inventoryId}/expiration-loss`. The API requires a prior active expiration block and a known expiration earlier than the supplied date. It deducts stock, writes `InventoryLoss` and reconciles reservations transactionally; a stable request ID prevents a repeated confirmation from deducting stock twice. A real REST and SQL test verified a partial loss, conflicting replay and excess quantity. Valuation and the run/clock validation of the supplied date are not yet implemented. The demonstrator does not keep a separate history of the previous expiration date or that date-change decision. Missing expiration must not be silently treated as valid or replaced by an invented date.

After temperature or humidity exposure, place affected goods in environmental quarantine and create inspection work. Each affected item has mutually exclusive configured outcomes: initially 1% irrecoverable, 20% repairable and 79% requiring no repair. Record the draw or outcome so retries do not redraw it. Goods requiring no repair become available after inspection; successfully repaired goods become available after repair, without an additional storage task. In both cases, other applicable blocks still prevent availability.

An item found irrecoverable after humidity inspection is lost automatically. A repairable item whose expiration date is already past at that decision is also lost automatically. Neither case needs Sam's confirmation. Record and account for each loss exactly once. These specific decisions supersede older guide text suggesting that Sam must confirm every humidity loss; other expiration-loss decisions remain as described above.

## Operational boundaries and validation

- Apply and clear each block transactionally with the relevant task, inventory and loss events. A retry or repeated sensor reading must not duplicate inspection, repair, alerts, stock deductions or costs.
- The absence of one block does not prove availability: receiving/placement status, other blocks, location, physical quantity and the game date still matter. The current reconciler counts only mapped A/B stock and excludes active blocks and non-empty unverified statuses, but does not establish every eligibility rule or independently validate the game date.
- Staff complete their current task before taking a new humidity-priority inspection or repair; staff availability and simulated work time remain governed by the [warehouse task design](TDA-warehouse-task-design.md).
- Prevent control commands or a corrected reading from automatically clearing an inspection or repair that has not been completed. The role and implementation of corrective controls remain to be designed.
- Use simulated timestamps consistently for readings, expiry and tasks. Define the timezone and exact boundary for the expiration date, and how shared SCO inventory behaves if multiple games run concurrently.
- Validate threshold units and ranges, the selection of applicable policies, physical quantity conservation, partial lot outcomes, alerts, losses and the interaction of both blocks with real IRIS and REST tests. Test simultaneous humidity and expiry blocks and verify that clearing either one alone never releases the goods.

Task 1.12 defined the model. Readings, policies, current blocks, expiration checks, correction and confirmed expiration loss are implemented; continuous monitoring and inspection/repair workflows remain tasks 14 and 15. Expiration loss valuation and authoritative clock validation remain under tasks 20 and 42. Task 13 covers receiving. A real integration test created isolated test data; a subsequent game test scanned the existing positive inventory and created 47 expiration blocks: 25 expired and 22 missing dates. These are retained in IRIS along with their alerts.

The [inspection, repair and loss design](TDA-inspection-loss-design.md) details the proposed work and accounting without claiming that the pending events are processed.


## Environmental automation in the demonstrator

Sam approved an initial per-article interval of 16-24 degrees C and 40-60% relative humidity. `TDA.DefaultEnvironment.Apply()` filled missing policies on the 31 physical demonstration articles without changing existing policies; the local pre-update backup is `external/dur/tda-environment-setup/before-1893623f7480423d8266047cac2132c2.json`. Policies remain editable by article. The easy, hard and catastrophic scenario files contain readings for A and B every six simulated hours; their temperature and humidity variations increase with difficulty. They are indoor simulated readings, not outdoor weather.

An out-of-range reading creates one environmental block and an employee inspection task per affected inventory row, even when both temperature and humidity are out of range. The reading timestamp must lie within the elapsed game period. On completed work, each whole item receives one persisted outcome: loss, repair or good, using the game's fixed probabilities. Irrecoverable goods and goods already expired at the repair decision are recorded as automatic losses; good quantities retain their physical lot and other independent blocks. Repairable quantities stay quarantined until priority repair work is completed. If expiration occurs during repair, the repaired quantity retains an expiration block for Sam's decision. Quarantine does not clear an expiration block.

Affected preparation packages in the same game are cancelled and can be replanned without losing the underlying customer reservation. If a lot is allocated to another simultaneous game, the inspection requests review rather than guessing. Missing provenance, non-whole quantities, stock changed since the reading and quantities above 100,000 likewise require review. The review-resolution interface and cross-game stock isolation remain unfinished. Tests used selected fixture lots rather than applying a reading to the shared warehouse, and verified combined excursions, loss, repair, independent blocks, priority work and package reallocation.
