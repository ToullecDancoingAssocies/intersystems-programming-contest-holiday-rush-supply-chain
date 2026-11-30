# Assortment details

These are fictional replacements for the original contest products. Historical quantities, prices, dates and transactions were retained and now refer to the replacement products; they are not real records for those products. The composition has been rebuilt, reducing the original 39 BOM rows to 16.

Some components represent bundles to keep the original total of 16 component IDs:

- PART-DECOR: Christmas ornaments and nativity figurines.
- PART-AID: emergency blanket, FFP3 mask, saline solution, bandages and adhesive dressings. This is a conceptual list, not a medical kit specification.
- PART-UNIFORM: ten pairs of shorts, ten pairs of socks and hiking boots.
- PART-SCOUT: ten copies of *Scouting for Boys* and a French Opinel knife.
- PART-BRIE: Brie de Meaux and a cheese knife.
- PART-WINE: Bordeaux red wine, dark chocolate and raspberries.
- PART-DELI: duck foie gras, Serrano ham, fig jam and Italian Parmesan.
- PART-COSTUME: costume accessories and party supplies.
- PART-XBOX: Xbox Series X and GTA 6.
- PART-DRONE: drone and scooter.

One unit in the BOM means one complete bundle for these components. The old-to-new identifier mapping is recorded in `documentation/remap_products.py`.

## Sample substitutes

The following fictional alternatives have `Is Alternate` and `SubstituteFor` set to `YES` as requested. `SubstituteFor` is used as a flag here; the CSV does not identify the replaced component when populated this way. The intended pairings are:

- `PART-SPRUCE` replaces `PART-FIR` in `PROD-XMAS`.
- `PART-LED` replaces `PART-LIGHTS` in `PROD-XMAS`.
- `PART-CHEESEALT` replaces `PART-BRIE` in `PROD-CHEESE`.
- `PART-DELIPEC`, `PART-DELICOM` and `PART-DELIBEA` each replace `PART-DELI` in `PROD-GOURMET`, substituting Pecorino, Comté or Beaufort respectively for Parmesan. The other foods remain the same.
- `PART-BURG` replaces `PART-WINE` in `PROD-CHEESE`, substituting Burgundy red wine for Bordeaux red wine while keeping the dark chocolate and raspberries.

These are illustrative alternatives, not extra required components. Synthetic inventory and purchasing records have been created for them; compatibility with the contest import format has not been verified.

## Synthetic scenarios

Records prefixed `SYN-FULL-` were generated for the December 11, 2026 snapshot. They include varied order dates, quantities, values, delivery dates, completed and in-transit shipments, stock, thresholds and weekly forecasts. Existing original records were retained. Inventory is a snapshot and is not reconstructed from the full transaction history. The records are fictional; supplier assignments and prices are generated examples and must not be interpreted as real commercial relationships or quotations. Import compatibility has not been tested.
