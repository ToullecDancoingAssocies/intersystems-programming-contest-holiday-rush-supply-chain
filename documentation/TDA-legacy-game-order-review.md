# Legacy game-order links without SCO orders

## Inspection on 20 December 2026

In the local `SC` namespace, a read-only left join found 4 `TDAGameOrder` records without a corresponding `SalesOrder`, out of 137 game-order links at the time of inspection. The event IDs are `test-001`, `test-002` and two `quick-order` records. Three have a historical pickup marker. This is a local observation, not a guarantee about another instance or future data.

```sql
SELECT g.ID, g.RunID, g.EventID, g.PickupBy
FROM SC_Data.TDAGameOrder g
LEFT JOIN SC_Data.SalesOrder s ON s.uid = g.ID
WHERE s.uid IS NULL
```

## Treatment

Keep these historical records unchanged. Their payload and pickup marker do not prove that an SCO sale, physical delivery, revenue or stock movement occurred. Do not generate missing orders, convert the markers into shipments or delete these records automatically. If a historical game needs investigation, an operator can inspect the run, payload and supporting source evidence and decide on an explicit, separately authorized correction.

The operational preparation query joins the game link to the SCO order and order lines, so these orphans do not enter that preparation workflow. The game-order listing and legacy scoring marker still expose historical game records; they do not currently label an orphan explicitly. Consumers must not interpret a listed legacy record or marker as evidence of a physical shipment. New game orders create the SCO order, lines and game link transactionally. Broader referential checks and historical recovery remain separate work.
