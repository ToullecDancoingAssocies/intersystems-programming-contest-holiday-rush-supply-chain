-- A executer une seule fois si les colonnes sont absentes.
ALTER TABLE SC_Data.UnitOfMeasure ADD SIUnitId INTEGER;
ALTER TABLE SC_Data.UnitOfMeasure ADD ConversionFactor NUMERIC(30,18);
ALTER TABLE SC_Data.UnitOfMeasure ADD CONSTRAINT UnitOfMeasureSIUnitFK FOREIGN KEY (SIUnitId) REFERENCES SC_Data.UnitOfMeasure (ID);
