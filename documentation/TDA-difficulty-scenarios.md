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
