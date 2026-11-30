# Additional synthetic supply chain concepts

These files are fictional examples for the contest snapshot of December 11, 2026. They are application-level CSVs, not verified SCO import templates. Model properties, units, types and integration mappings must be checked against the running SCO instance.

| File | Purpose | Interpretation |
| --- | --- | --- |
| humidityReadings.csv | Recorded relative humidity by location and time | Synthetic warehouse readings, in percent. |
| humidityPolicies.csv | Humidity warning and critical levels | Synthetic operational thresholds, not evidence of product damage. |
| productSupplier.csv | Product-to-supplier relationships and estimated lead time | Links are derived from existing purchase order lines; lead times are invented estimates. These associations do not establish real commercial relationships. |
| stockReservations.csv | Stock allocated to sales order lines | Only selected open synthetic order lines are represented; reservations are not a complete view of every order. |
| componentSubstitutions.csv | Explicit original and alternative components per assortment | Quantities express a 1:1 substitution between whole components or bundles. |
| inventoryLosses.csv | Illustrative historical loss events | Recorded quantities are assumed to have already been removed from the inventory snapshot; do not subtract them again. The snapshot is not reconstructed from a complete movement history. |
| shippingCosts.csv | Illustrative shipment costs | Estimates cover selected synthetic shipments only; missing cost is unknown, not zero. |
| preparationCapacity.csv | Daily preparation capacity at the warehouse | Estimated maximum number of assortments per day; no existing workload is allocated. |

Reserved stock must be aggregated by product and location before subtracting it from the snapshot. A reservation is not tied to a specific lot. `componentSubstitutions.csv` gives explicit replacement links while the existing `BOM.csv` keeps the previously requested `YES` flag; SCO compatibility of that flag and mapping remains unverified. Humidity values and thresholds are examples, not actual sensor data. The warehouse remains in its original location in the United States.
