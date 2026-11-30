# Proposed SCO property extensions

The authoritative proposed attribute definitions are in `../models/TDA-sco-attributes.json`. Apply the attributes to the existing `SC.Data.Product`, `SC.Data.SalesOrder` and `SC.Data.ProductSupplier` classes using the SCO model API or by carefully merging them into the existing class definitions. Do not replace existing `SC.Data` classes with new minimal definitions: doing so could remove prior customizations. Never change `SC.Core` classes.

The seven `TDA-*.cls` files in this directory define application-owned persistent classes. They and `../models/TDA-custom-tables.sql` are alternative definitions for the same conceptual tables; do not install both independently. The existing SQL schema and Python module deployment paths must be validated against the compiled classes before installation. No classes or attributes have been deployed or compiled in the target IRIS instance.

The classes preserve source columns but do not implement foreign keys, value-range validation, reservation reconciliation or loading. Those concerns remain separate from the integration engine that the user will provide. Compiling into an isolated namespace and testing SQL projections, date types, indexes and upgrade behavior are required before deployment.
