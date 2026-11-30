-- Application-owned tables. Execute in the intended IRIS namespace only after review.
-- This defines the schema only; it does not import or modify contest data.

CREATE TABLE TDA.HumidityReading (
    uid VARCHAR(256) NOT NULL PRIMARY KEY,
    locationId VARCHAR(256) NOT NULL,
    observedAt TIMESTAMP NOT NULL,
    relativeHumidity NUMERIC(5,2) NOT NULL,
    unitOfMeasure VARCHAR(32) NOT NULL,
    source VARCHAR(256)
);

CREATE TABLE TDA.HumidityPolicy (
    uid VARCHAR(256) NOT NULL PRIMARY KEY,
    locationId VARCHAR(256) NOT NULL,
    warningPercent NUMERIC(5,2) NOT NULL,
    criticalPercent NUMERIC(5,2) NOT NULL
);

CREATE TABLE TDA.StockReservation (
    uid VARCHAR(256) NOT NULL PRIMARY KEY,
    salesOrderId VARCHAR(256) NOT NULL,
    salesOrderLineId VARCHAR(256) NOT NULL,
    productId VARCHAR(256) NOT NULL,
    locationId VARCHAR(256) NOT NULL,
    quantity NUMERIC(18,3) NOT NULL,
    unitOfMeasure VARCHAR(32) NOT NULL,
    reservedAt TIMESTAMP NOT NULL,
    status VARCHAR(64) NOT NULL
);

CREATE TABLE TDA.InventoryLoss (
    uid VARCHAR(256) NOT NULL PRIMARY KEY,
    inventoryRecordId VARCHAR(256) NOT NULL,
    productId VARCHAR(256) NOT NULL,
    locationId VARCHAR(256) NOT NULL,
    quantity NUMERIC(18,3) NOT NULL,
    unitOfMeasure VARCHAR(32) NOT NULL,
    occurredAt TIMESTAMP NOT NULL,
    reason VARCHAR(256) NOT NULL
);

CREATE TABLE TDA.PreparationCapacity (
    uid VARCHAR(256) NOT NULL PRIMARY KEY,
    locationId VARCHAR(256) NOT NULL,
    capacityDate DATE NOT NULL,
    maxAssortments NUMERIC(18,3) NOT NULL,
    unitOfMeasure VARCHAR(32) NOT NULL,
    source VARCHAR(256)
);

-- Retains the complete source relationship while SCO BOM semantics are verified.
CREATE TABLE TDA.ComponentSubstitution (
    uid VARCHAR(256) NOT NULL PRIMARY KEY,
    productId VARCHAR(256) NOT NULL,
    originalItemId VARCHAR(256) NOT NULL,
    substituteItemId VARCHAR(256) NOT NULL,
    originalQuantity NUMERIC(18,3) NOT NULL,
    substituteQuantity NUMERIC(18,3) NOT NULL,
    unitOfMeasure VARCHAR(32) NOT NULL
);

-- Shipment-level observations; canonical shipment shippingCost may hold an aggregate.
CREATE TABLE TDA.ShipmentCostObservation (
    uid VARCHAR(256) NOT NULL PRIMARY KEY,
    shipmentType VARCHAR(32) NOT NULL,
    shipmentId VARCHAR(256) NOT NULL,
    carrierId VARCHAR(256) NOT NULL,
    amount NUMERIC(18,2) NOT NULL,
    currency VARCHAR(16) NOT NULL,
    source VARCHAR(256)
);
