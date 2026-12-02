-- Application-owned tables. Execute in the intended IRIS namespace only after review.
-- This defines the schema only and does not import or modify contest data.

CREATE TABLE IF NOT EXISTS SC_Data.HumidityReading (
    uid VARCHAR(256) NOT NULL PRIMARY KEY,
    locationId VARCHAR(256) NOT NULL,
    observedAt TIMESTAMP NOT NULL,
    relativeHumidity NUMERIC(5,2) NOT NULL,
    unitOfMeasureId INTEGER NOT NULL REFERENCES SC_Data.UnitOfMeasure (ID),
    source VARCHAR(256)
);

-- HumidityPolicy : voir TDA-create-humidity-policy.sql (creation rejouable).

CREATE TABLE IF NOT EXISTS SC_Data.StockReservation (
    uid VARCHAR(256) NOT NULL PRIMARY KEY,
    salesOrderId VARCHAR(256) NOT NULL,
    salesOrderLineId VARCHAR(256) NOT NULL,
    productId VARCHAR(256) NOT NULL,
    locationId VARCHAR(256) NOT NULL,
    quantity NUMERIC(18,3) NOT NULL,
    unitOfMeasureId INTEGER NOT NULL REFERENCES SC_Data.UnitOfMeasure (ID),
    reservedAt TIMESTAMP NOT NULL,
    status VARCHAR(64) NOT NULL
);

CREATE TABLE IF NOT EXISTS SC_Data.InventoryLoss (
    uid VARCHAR(256) NOT NULL PRIMARY KEY,
    inventoryRecordId VARCHAR(256) NOT NULL,
    productId VARCHAR(256) NOT NULL,
    locationId VARCHAR(256) NOT NULL,
    quantity NUMERIC(18,3) NOT NULL,
    unitOfMeasureId INTEGER NOT NULL REFERENCES SC_Data.UnitOfMeasure (ID),
    occurredAt TIMESTAMP NOT NULL,
    reason VARCHAR(256) NOT NULL
);

CREATE TABLE IF NOT EXISTS SC_Data.PreparationCapacity (
    uid VARCHAR(256) NOT NULL PRIMARY KEY,
    locationId VARCHAR(256) NOT NULL,
    capacityDate DATE NOT NULL,
    maxAssortments NUMERIC(18,3) NOT NULL,
    unitOfMeasureId INTEGER NOT NULL REFERENCES SC_Data.UnitOfMeasure (ID),
    source VARCHAR(256)
);

-- Retains the complete source relationship while SCO BOM semantics are verified.
-- ComponentSubstitution : voir TDA-create-component-substitution.sql.

-- Shipment-level observations. The canonical shipment shippingCost may hold an aggregate.
CREATE TABLE IF NOT EXISTS SC_Data.ShipmentCostObservation (
    uid VARCHAR(256) NOT NULL PRIMARY KEY,
    shipmentType VARCHAR(32) NOT NULL,
    shipmentId VARCHAR(256) NOT NULL,
    carrierId VARCHAR(256) NOT NULL,
    amount NUMERIC(18,2) NOT NULL,
    currency VARCHAR(16) NOT NULL,
    source VARCHAR(256)
);
