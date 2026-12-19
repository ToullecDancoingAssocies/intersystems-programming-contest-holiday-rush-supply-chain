# Game settings and per-run configuration - task 1.4

## Purpose and current state

Developers configure test scenarios; Sam does not change these technical settings during a game. `SC_Data.TDAWarehouseSetting` stores one global value, unit and description per setting. The authenticated API can read and modify these values. New `TDAGameRun` records now capture a versioned settings snapshot in `SettingsSnapshot`; `GET /game-runs/{runId}/settings` reads it. Global updates and game creation use the same database row lock and transaction. Existing runs retain SQL NULL and the read route returns 409 for them; historical settings are not invented. Code paths that update settings outside this protocol can bypass the lock. The supplier and carrier actors, attendance logic and provisional warehouse scheduler consume relevant snapshot values; other workflows remain unfinished.

On 19 December 2026, the inspected instance held the following values. They are the values observed in that instance, not a guarantee about another deployment:

| Setting | Value | Unit |
| --- | ---: | --- |
| `BASE_HOURLY_WAGE` | 8 | USD/hour |
| `OVERTIME_PREMIUM` | 0.25 | ratio |
| `PRODUCTIVITY_KG_PER_HOUR` | 10 | kg/hour |
| `PICKUP_TRIGGER_KG` | 100 | kg |
| `PICKUP_CAPACITY_KG` | 100 | kg |
| `PICKUP_COST` | 50 | USD |
| `OVERSIZED_PICKUP_COST` | 75 | USD |
| `INBOUND_DAMAGE_PROBABILITY` | 0.02 | ratio |
| `SUPPLIER_DELAY_SIGMA_HOURS` | 24 | hour (provisional; requires calibration) |
| `HUMIDITY_LOSS_PROBABILITY` | 0.01 | ratio |
| `HUMIDITY_REPAIR_PROBABILITY` | 0.20 | ratio |
| `STORAGE_USD_PER_KG_HOUR` | 0.0001 | USD/kg/hour (provisional) |
| `ABSENCE_BASE_PROBABILITY` | 0.02 | ratio (provisional) |
| `ABSENCE_INCREASE_PER_OVERTIME_HOUR` | 0.002 | ratio/hour (provisional) |

The four provisional values were initialized on 19 December 2026 after the earlier inspection found them unset; they require calibration against complete games. Unknown values remain JSON null rather than zero. Reading the settings requires `TDA_API:USE`; updating additionally requires `TDA_CONFIG:USE`. The replayable JWT setup creates the non-public resource and the `TDA_CONFIG_DEV` role but does not assign that role to existing users. Warehouse setup grants the developer role SQL `SELECT` and `UPDATE` on settings. Give player roles only the SQL privileges required by their routes; they must not receive direct SQL `UPDATE` on settings. Both snapshot creation and developer updates lock the `CONFIG` row in `TDAReservationControl`, so a player need not update the settings table merely to start a game. The existing demonstration account `TDA` has `%All` on the observed instance and therefore also passes the developer check; a player must use a separate restricted account. Real REST tests with temporary restricted accounts verified both the denial and authorized update.

## Design decision: freeze one configuration per run

Keep `TDAWarehouseSetting` as the editable source for future games and `TDAGameRun` as the authoritative run. At the start of a new game, copy the settings and their units into an immutable snapshot associated with that run. Existing `DurationSeconds` and `HourSeconds` remain the run's authoritative clock configuration; the snapshot must not introduce a competing value for either. A later change to global settings applies only to games started afterwards.

For this demonstrator, the implementation uses **one versioned JSON snapshot column on `TDAGameRun`** instead of an additional table. The model setup adds a nullable `VARCHAR(16000)` column when absent, leaving existing runs unchanged. Future workflows must explicitly read the snapshot and reject missing required values.

Example of the intended snapshot shape; values below are illustrative and abbreviated, and decimal values are represented as strings to preserve precision:

```json
{
  "version": 1,
  "settings": {
    "BASE_HOURLY_WAGE": {"value": "8", "unit": "USD/hour"},
    "OVERTIME_PREMIUM": {"value": "0.25", "unit": "ratio"},
    "STORAGE_USD_PER_KG_HOUR": {"value": null, "unit": "USD/kg/hour"}
  }
}
```

The snapshot contains every setting known to the starting implementation, not just the three in the example. It preserves keys, values and units; descriptions remain in the developer configuration. A version identifies the snapshot format so future changes are explicit. Once created, a run's snapshot is not edited when global settings change.

## Start and execution contract

1. Validate game ID, duration, speed and the relevant configuration. Preserve nulls explicitly; never substitute zero for an unknown value.
2. Read a consistent set of global settings and create the game run and snapshot in one transaction. Configuration updates and snapshot creation must use a shared locking or version-check protocol so a concurrent update cannot produce a mixture of two configurations. The API provides this guarantee for writers that use its shared locking protocol.
3. Before an enabled workflow needs a setting, require its snapshot value to be present and valid. The provisional storage and absence values require real-game calibration. The exact API error and whether a partial game may start without a required value must be specified during implementation; never replace an unknown value with zero.
4. All game calculations read their run's snapshot rather than the mutable global settings. They must use its units and validate relationships such as humidity outcome probabilities totaling no more than one, and strictly positive productivity and pickup capacities.
5. Once the run is committed, changing a global setting never changes its snapshot. Random outcomes needed during the game are persisted separately; a reproducible random seed is not required by the agreed rules.

The `.game` file controls its current scenario and clock inputs, while the global table supplies developer settings at run creation. Supplier-specific prices and weights, environmental policies and other reference data may also need per-run consistency; their snapshot scope is not yet defined and must be designed with their corresponding workflows. They are not implicitly frozen by this proposal.

## Existing runs and delivery

Runs created before snapshot support cannot be assigned historical values with confidence. Do not silently fill their snapshots from today's global configuration. A future implementation must explicitly distinguish legacy runs and define whether they can continue; any migration or cleanup requires its own review.

Task 1.4 establishes this model. Task 2 is in progress: a real REST and SQL test verified two snapshots across a global setting update, and the original value was restored. Calibration and use by dependent workflows remain outstanding. Task 3 covers developer-only authorization.
