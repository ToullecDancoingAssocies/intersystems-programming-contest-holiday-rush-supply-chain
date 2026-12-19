# Controlled schema evolution - task 1.18

## Scope

This plan prepares the existing IRIS schema for incremental application changes. It does not execute a migration, change SCO classes, correct data or deploy the undeployed warehouse-cost draft. `tests/TDA-TestCreateModels.py` creates missing model tables and checks selected columns. `CREATE TABLE IF NOT EXISTS` does not alter an existing table, and the loader checks only the two named `TDAInventoryBlock` constraints, not complete schema equivalence. A successful loader execution is therefore not evidence that every column, type, foreign key or business invariant is correct.

Use the native SCO schema where verified and the smallest necessary extensions. The actual canonical SCO instance may differ from the local instance and is not assumed available. The [business integrity design](TDA-business-integrity-design.md) and [SCO integrity review](TDA-SCO-integrity-review.md) distinguish proposed invariants from observed enforcement, including `NoCheck=1` references.

## Migration contract

1. Identify the namespace, IRIS version and intended target database. Capture the model version, current definitions, row counts and a recoverable backup using the site's established procedures before a change. Do not copy data out of, drop, truncate or rewrite existing tables as an implicit setup step.
2. Preflight each affected table and column in IRIS metadata: name, data type, length, precision, nullability, primary and unique keys, foreign-key target and compiled `NoCheck`, and compatibility with application code. Distinguish an absent object from an incompatible existing object. Check actual behavior on disposable or rolled-back test data where metadata alone is insufficient.
3. Before tightening a constraint, report nulls, invalid references, duplicates and incompatible values with counts and sufficient identifiers for review. Existing `TDAGameOrder` records without matching sales orders, unlocated physical inventory, missing lots and expiration dates are known categories, not records to silently delete or fabricate. Keep historical losses, alerts and existing SCO data intact. The planned snapshot column must leave prior game runs explicitly without an invented historical configuration.
4. Apply an ordered, versioned, replayable migration to project-owned structures only after its preconditions pass. Prefer additive changes and explicit backfill policies. For native SCO classes and data, first verify compatibility and choose the least intrusive supported mechanism; do not assume that altering an SCO class is required. An incompatible pre-existing definition or data must produce a clear failure rather than a false success.
5. Account for IRIS DDL transaction semantics in the actual target version; do not assume all schema changes roll back like DML. Each migration must state its safe restart procedure, completion marker, backup/restore or corrective action and partial-failure behavior. Do not mark a migration complete before its postconditions pass.
6. Re-read metadata and check the intended columns, types, nullability, uniqueness and compiled foreign-key behavior. Exercise valid and invalid representative operations in an isolated test namespace or with transactions known to roll back. Verify application REST behavior and SQL results. Repeat the migration to establish its replay behavior, and ensure unrelated data and historical records remain unchanged.

## Immediate sequence

- **Game configuration (task 2):** introduce a versioned per-run configuration snapshot without populating legacy runs with guessed values. Coordinate global configuration writes and run creation so the snapshot is consistent. Validate JSON size and supported IRIS column type; update loader and postconditions as part of implementation. Unset rates remain explicit nulls and dependent workflows must report missing configuration.
- **Authorization (task 3):** define and deploy the smallest separate IRIS developer permission for modifying settings; preserve ordinary read and game operations for appropriately authorized users. Test both authorized and denied users without exposing credentials. Do not remove the existing `TDA_API` check.
- **Other workflows:** implement new fields, references and constraints only alongside their actual receiving, staff, package, pickup, loss or accounting feature. The 22-table warehouse draft is a conceptual source, not a migration. Check SCO objects first and do not duplicate authoritative inventory, orders or alerts.

## Release and verification

Version each future migration in the repository with preconditions, forward operations, postconditions and recovery instructions. Test first on an isolated IRIS database with representative legacy data; then validate against the intended namespace. Where setup scripts include reference or history loading, recognize that they modify the database and do not run them merely for a read-only schema check. Never run the destructive imported-data deletion test as part of migration verification.

Task 1.18 completes the evolution plan; the migrations, implementation and real integration tests remain part of the corresponding feature tasks. No schema or runtime behavior was changed by this review.
