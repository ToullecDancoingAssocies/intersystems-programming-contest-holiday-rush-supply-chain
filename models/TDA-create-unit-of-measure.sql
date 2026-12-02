-- Namespace SC. Les identifiants sont stables et les valeurs existantes conservees.
CREATE TABLE IF NOT EXISTS SC_Data.UnitOfMeasure (
    ID INTEGER NOT NULL PRIMARY KEY,
    Code VARCHAR(32) NOT NULL UNIQUE,
    Label VARCHAR(128) NOT NULL,
    SIUnitId INTEGER,
    ConversionFactor NUMERIC(30,18),
    FOREIGN KEY (SIUnitId) REFERENCES SC_Data.UnitOfMeasure (ID)
);
INSERT INTO SC_Data.UnitOfMeasure (ID, Code, Label) SELECT 1, 'KG', 'Kilogramme' WHERE NOT EXISTS (SELECT 1 FROM SC_Data.UnitOfMeasure WHERE ID = 1 OR Code = 'KG');
INSERT INTO SC_Data.UnitOfMeasure (ID, Code, Label) SELECT 2, 'EACH', 'Unite' WHERE NOT EXISTS (SELECT 1 FROM SC_Data.UnitOfMeasure WHERE ID = 2 OR Code = 'EACH');
INSERT INTO SC_Data.UnitOfMeasure (ID, Code, Label) SELECT 3, 'PERCENT', 'Pourcentage' WHERE NOT EXISTS (SELECT 1 FROM SC_Data.UnitOfMeasure WHERE ID = 3 OR Code = 'PERCENT');
INSERT INTO SC_Data.UnitOfMeasure (ID, Code, Label) SELECT 4, 'ASSORTMENT', 'Assortiment' WHERE NOT EXISTS (SELECT 1 FROM SC_Data.UnitOfMeasure WHERE ID = 4 OR Code = 'ASSORTMENT');
INSERT INTO SC_Data.UnitOfMeasure (ID, Code, Label) SELECT 5, 'DAY', 'Jour' WHERE NOT EXISTS (SELECT 1 FROM SC_Data.UnitOfMeasure WHERE ID = 5 OR Code = 'DAY');
