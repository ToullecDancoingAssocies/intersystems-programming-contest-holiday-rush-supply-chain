-- Executer apres TDA-create-unit-of-measure.sql dans le namespace SC.
CREATE TABLE IF NOT EXISTS SC_Data.ComponentSubstitution (
    ID VARCHAR(256) NOT NULL PRIMARY KEY,
    ProductId VARCHAR(256) NOT NULL,
    OriginalItemId VARCHAR(256) NOT NULL,
    SubstituteItemId VARCHAR(256) NOT NULL,
    OriginalQuantity NUMERIC(18,3) NOT NULL,
    SubstituteQuantity NUMERIC(18,3) NOT NULL,
    UoMId INTEGER NOT NULL,
    FOREIGN KEY (UoMId) REFERENCES SC_Data.UnitOfMeasure (ID)
);
