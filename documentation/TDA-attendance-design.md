# Attendance and absence model - task 1.10

## Agreed rules

At the start of each scheduled employee shift, determine whether the employee is present. Sam is not warned before the absence; it is observed when the employee's shift starts. An existing absence continues for its recorded duration without another absence draw during that period.

An absence lasts one, two or three consecutive **calendar days**, selected uniformly when the absence begins. Weekends count toward its duration, even though the warehouse is closed. For example, an absence beginning on Friday for three days covers Friday, Saturday and Sunday; Monday is the next scheduled working day after that absence. A new absence decision is made on Monday when that shift begins.

An absent employee is paid for the normal eight hours on scheduled working days, but does not work those hours. Previously planned overtime is not worked or paid while the employee is absent. Weekends are not paid, including weekends inside an absence. An employee who is present is paid for hours worked, including time waiting for work, and receives the configured premium for actual overtime.

The chance of an absence has a configurable baseline and increases with overtime **actually worked by that employee** during the preceding four weeks, with a random factor. Each employee begins a new game with zero overtime history for the preceding four weeks. The baseline, increase and final formula still require calibration. Random outcomes needed by the ongoing game must be recorded; reproducible random seeds are not required.

## Existing state

The deployed `TDAAttendance` now records one employee outcome per game and workday, including its simulated observation time, absence end, probability, draw and prior overtime. It is not the same structure as the undeployed warehouse draft. The [staff design](TDA-staff-design.md) separates an employee's planned shift and overtime instruction from actual attendance.

The implemented attendance calculation uses a linear probability capped at one. Provisional settings are 0.02 baseline and 0.002 increase per hour of overtime; they are snapshotted for new games but have not been calibrated against complete games. At each weekday team start, the running game engine records attendance once; an absence lasts one to three calendar days and is reused until its end without another draw. A `STAFF_ABSENCE` alert is created when a new absence is observed. `GET /game-runs/{runId}/attendance/{date}` reads outcomes. A direct POST for a team only creates outcomes during that team's current shift; replaying recorded outcomes does not redraw them. Real REST and SQL tests exercised guaranteed absence, guaranteed presence, retries and two hours of prior overtime.

For completed earlier shifts with a recorded `PRESENT` outcome, the current calculation treats scheduled overtime as worked, including paid idle time, and accounts for a game starting within a shift. The provisional warehouse scheduler records task work intervals, but those intervals do not yet determine paid idle time or actual attendance, and early departures within a shift are not supported. If a prior expected weekday attendance record is missing, it stops rather than assuming no overtime; restart/backfill is part of task 22. Paid absence and overtime are included in the read-only accrued-payroll calculation. The scheduler handles supported receiving, repair, putaway and preparation tasks; full recovery and accounting remain incomplete.

## Minimal data design

Prefer existing suitable SCO records if their semantics are verified. Otherwise, use the existing employee and shift design plus an attendance record per scheduled employee shift, rather than introducing an independent attendance ledger and a second paid-hours ledger.

An attendance record should identify its game, employee and scheduled shift, and record at least the following, with simulated timestamps where applicable:

- The observed status, such as present or absent, and the time the outcome was observed. Exact stored status values remain to be chosen.
- For an absence that starts on that shift, its start calendar date, selected duration and end date; retain enough information to recognize that it is still ongoing on later shifts. Absence can cover a weekend without creating paid weekend shifts. The existing draft attendance fields need review before use.
- For a present employee, actual start and end or equivalent recorded work intervals, including paid idle time, and actual overtime. For an absent employee, zero actual work and overtime, with eight normal paid hours for each scheduled working day covered by the absence.
- The values or references needed to apply the run's fixed wage and overtime premium. Cost calculation and allocation must count the same paid time once, not once for the shift and again for each task.

Persisting an absence's end date or an equivalent `absent-through` value on the employee's run-specific state may be used to resume an ongoing absence. Keep the original observed outcome traceable; do not generate a fresh random absence for each day of the same absence. Maintain run isolation and prevent duplicate attendance decisions for a scheduled shift, including when a scheduler retries or restarts.

## Calculation and boundaries

For a new absence decision, calculate the employee's preceding four weeks from actual completed overtime, not scheduled overtime or paid absence hours. A practical implementation may use the 28 simulated calendar days before the shift as the calculation window; the exact inclusion boundary must be specified and tested before implementation. At game start, the earlier portion of the window contributes zero as agreed.

Use the per-run snapshot for configured probability parameters when it becomes available. If either required parameter is unknown, the absence workflow cannot calculate its configured probability; report the missing configuration rather than inventing a value. The proposed linear function and its cap require calibration and validation before becoming the game rule.

At the start of a shift covered by a recorded absence, reuse the ongoing absence and do not draw again. Otherwise draw once and persist the outcome; if absent, draw and persist the uniformly selected duration. On an absent scheduled working day, record eight paid normal hours and no actual overtime. No shift is generated or paid for a closed weekend merely because an absence spans it.

When no employee is present, tasks do not progress. If another employee has already planned overtime, that employee continues until the planned departure, within the ten-hour limit. Sam may choose additional individual overtime under the agreed timing rules; the exact boundary at Sam's departure remains to be specified. Staff scheduling and priority behavior are described in [the staff design](TDA-staff-design.md).

## Implementation and verification

The scheduler must associate each decision with a run and shift, use simulated time, persist its result atomically, and avoid drawing twice after retries, concurrent calls or a restart. Planned, actual and paid hours must remain distinguishable for productivity, overtime history and profitability. Define how a game starting partway through a scheduled shift initializes attendance; do not invent a past random decision.

Real IRIS and REST tests must cover a present employee with idle paid time, an absent employee with planned overtime, one-, two- and three-day durations, a Friday-to-Sunday absence, an absence spanning two working days, restart/retry without a second draw, zero initial history, actual overtime in the four-week window, missing probability settings and the ten-hour daily limit. No such end-to-end scheduler or attendance test has yet been performed.

Task 1.10 defines the model. Task 6 remains in progress for calibration and complete-game validation; task 4 covers staff and attendance operations, task 20 covers costs and task 22 covers recovery. Tests create isolated attendance rows and retain their uniquely identified alerts as communicated.
