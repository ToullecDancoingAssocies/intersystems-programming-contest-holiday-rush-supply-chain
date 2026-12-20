# Provisional difficulty scenarios - task 25

`games/TDA-easy.game`, `games/TDA-hard.game` and `games/TDA-catastrophic.game` are provisional inputs for the existing timed game engine. Each lasts 1,800 real seconds and represents approximately 90 simulated days, with one customer order per simulated day. The simulated hour is 0.833 real seconds, or 19.992 seconds per day, because the current IRIS game-run column stores three decimal places.

All three use the same nominal mean of 10 physical or assortment units per order. The generator samples a normal distribution with initial standard deviations of 1, 3 and 7 units respectively, rounds to whole units and clamps quantities to at least one. Rounding and the lower bound change the realized mean and standard deviation. These are provisional workload inputs, not calibrated evidence of game difficulty. The checked-in files use seeds 101, 202 and 303 so their test inputs remain stable; a random seed is not required for normal play.

`src/TDA-GenerateScenarios.py` can regenerate a file with `python src/TDA-GenerateScenarios.py easy games/TDA-easy.game --seed 101`. The other accepted difficulty names are `hard` and `catastrophic`. `tests/TDA-TestScenarios.py` validates the files and confirms their realized demand spreads increase. The generated inputs refer to the current demonstrator's `DAVOUT`, `PROD-XMAS`, `PROD-FAITH` and `PROD-AID` records; verify them on a new instance.

The files vary customer demand and contain simulated indoor readings in A and B every six hours. Temperature and humidity standard deviations increase with difficulty; readings are clamped to valid humidity bounds. The supplier, carrier, attendance, preparation and profitability flows are integrated for supported cases. A short isolated end-to-end game has passed, but the three full 90-day scenarios have not been played and balanced end to end. Task 25 remains in progress.

For the checked-in seeds, the following descriptive figures use the default 16-24 C and 40-60% limits. They describe the input readings, not the number of incidents or expected losses: one reading can affect multiple lots, and product policies may differ.

| Scenario | Mean order units | Order standard deviation | Temperature standard deviation | Humidity standard deviation | Out-of-range readings |
| --- | ---: | ---: | ---: | ---: | ---: |
| Easy | 10.09 | 1.03 | 0.50 C | 1.99 points | 0 / 720 |
| Hard | 10.00 | 3.10 | 2.01 C | 7.11 points | 149 / 720 |
| Catastrophic | 11.90 | 7.45 | 5.13 C | 14.64 points | 511 / 720 |

The greater-than-nominal catastrophic mean results from rounding and clamping negative draws. In particular, the high number of excursions could generate substantial quarantine and work; it is not evidence that the game is playable. Do not run these full scenarios against shared demonstration stock: their area-wide readings and advancing expiration checks change operational inventory. Use an isolated IRIS database with representative reference data, then measure throughput, backlog, stock, employee workload, alerts, profit and score across multiple seeds before setting difficulty or absence parameters.

## Isolated trial on 20 December

The first easy trial used an isolated IRIS copy and the full imported dataset. It stopped early when processing lag caused a team attendance request to arrive after the shift. Sensor changes now avoid recomputing reservations when eligible stock is unchanged, reservation metadata is read in batches, and engine polling yields to scheduled events and rotates between operations. Targeted real-IRIS reservation, preparation, environment and supplier-engine tests passed. A second easy trial was started from a copy of the clean baseline; its outcome must be checked before claiming the long scenario succeeds or is balanced.

The baseline database files were copied while IRIS was stopped. A Windows file copy preserved contents but lost Unix directory ownership and modes; the restored instance required its isolated durable directory ownership and restrictive permissions to be restored inside Linux before IRIS would start. Content hashes alone did not verify filesystem metadata. Never apply this repair to the main database.

The observed two-second delay per request was traced to Windows `localhost` attempting unavailable IPv6 before the IPv4-only isolated Gateway. Use `http://127.0.0.1:54881/api/compass/v1` for the isolated engine. The engine now groups consecutive same-step readings in one atomic request; invalid readings roll back the batch. A further isolated trial used that address.

That unattended easy trial subsequently completed all 90 orders and 720 readings with score 45/270, 23 orders collected and complete financial reporting. The final warehouse result was USD -50,883.37; the log records 59 carrier arrivals, including 41 empty handovers. Sam placed no supplier orders and made no interventions, and the implementation changed during the trial, including the exclusion of already blocked package contents from new automatic carrier requests. This is an end-to-end operational observation, not an unbiased balance measurement. Repeat the scenarios from identical clean initial data with a defined player strategy and a fixed code version before treating their difficulty or financial results as calibrated.

On 20 December at approximately 18:51 Paris time, unattended hard and catastrophic trials were started concurrently on separate copies of the baseline, without Sam purchasing or intervening. Their run IDs are `a62c1a0de1b94e9382badbd4d3e70924` and `b319fa03da114dc19a91f54a01091a6d`; their respective logs are under `external/tda-hard-validation-20261220/` and `external/tda-cat-validation-20261220/`. They share Docker resources but not IRIS databases or stock. Check the logs and final game state before claiming either trial completed, and do not infer calibrated difficulty from unattended runs.
