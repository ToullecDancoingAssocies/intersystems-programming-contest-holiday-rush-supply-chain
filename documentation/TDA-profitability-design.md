# Revenue, costs and profitability

## Operational report

`GET /game-runs/{runId}/financials?fromDate=YYYY-MM-DD&toDate=YYYY-MM-DD` reports the warehouse result, delivered packages and employee allocations for an inclusive date range. The report uses the game's simulated clock and USD. `GET /game-runs/{runId}/payroll` provides accrued staff pay. This demonstrator is not a general ledger or tax calculation.

Revenue is recognized when the carrier physically collects a package. A sales line and all the components of an assortment are currently kept in one package; separate lines can be delivered in separate visits. SCO sales shipment lines retain their sales values. The supplier cost of each physical portion is recognized either when sold or when lost, never both. Imported historical losses are not charged again.

Real carrier arrivals are charged, including empty visits. Employee pay includes paid attendance, applicable overtime and paid absences; repair work does not introduce a second labor charge. Storage is charged by weight and simulated time using the game's fixed rate. Tracked intervals start with initial stock or putaway and end at preparation completion or loss; canceled ready packages resume storage. Stock in the sampling area starts its storage interval when returned to A/B after control.

The starting storage rate and fictional supplier and sales prices are demonstrator assumptions and require calibration. Sale prices are frozen for each new game and order; initially they are 150% of the average supplier cost, or 150% of the sum of an assortment's component costs. No exchange rate is invented.

## Allocation

Source costs are counted once at warehouse level. Actual pickup fees are allocated to collected packages by weight; an empty visit remains a warehouse expense. In each ISO delivery week, paid labor, shared storage and loss costs are allocated to delivered packages by weight. Traceable storage is assigned directly to its package and excluded from shared storage. Costs in a week without delivered packages remain at warehouse level. Package allocations for an ongoing week are provisional and may change as more costs or deliveries occur; their delivery-week basis can differ from a selected reporting period.

For employees, the selected period's revenue and non-labor costs are allocated by paid hours, then each employee's own pay is deducted. If nobody has paid hours, employee allocations are unavailable and the warehouse result remains visible. Amounts are rounded to cents with deterministic allocation of remainders.

## Completeness and alerts

Unknown prices, unsupported or untracked storage changes, unscoped losses, missing attendance and other missing inputs are reported as incomplete; affected amounts and profit are null instead of silently treating them as zero. Legacy runs without storage tracking cannot provide a complete result. Simultaneous games sharing stock and out-of-band inventory changes can make the report incomplete and require review. The optional `runId` on an expiration-loss request attributes the loss and closes tracked storage in that game; older unscoped loss requests remain supported but cannot provide reliable game accounting.

`POST /game-runs/{runId}/profitability/check` compares each pair of complete ISO weeks, calendar months and calendar years contained in the game. The initial partial period is excluded. A decrease creates a retained `PROFITABILITY_DECLINE` alert for the warehouse or the employee concerned; repeating a check does not duplicate it. Checks are deferred when either result is incomplete. The running engine invokes the check at its daily and team-attendance checkpoints. Missed completed periods are checked on later calls, with at most 100 comparisons attempted per call.

Real IRIS tests cover partial handover, source values and employee reconciliation, scoped expiration loss, retained decline alerts, idempotency and incomplete-data handling. A short isolated game also passed from customer order to physical handover and financial result using the real engine and SIM carrier. Full 90-day scenario calibration and broader reconciliation of all exceptional combinations remain open.

During an unattended isolated easy-scenario trial, a complete intermediate report showed a loss, with frequent empty carrier visits and provisional storage charges contributing materially. This observation is not a calibrated difficulty result: the trial had no Sam purchasing strategy and its code was adjusted during the run. Automatic pickup now excludes packages whose contents are already blocked, expired or outside A/B; a visit can still arrive empty for other reasons and is charged when it does.

For a fixture run against shared stock, the simulation engine accepts `--expiration-inventory-id INVENTORY_ID` to restrict its expiration checks to the fixture lot. Normal games omit this option and check the whole inventory. Environmental readings still affect their entire area and must not be used in such a shared-stock fixture.
