-- A executer dans le namespace SC. Ne modifie pas une table existante.
CREATE TABLE IF NOT EXISTS SC_Data.HumidityPolicy (
    ID VARCHAR(256) NOT NULL PRIMARY KEY,
    LocationId VARCHAR(256) NOT NULL,
    WarningPercent NUMERIC(5,2) NOT NULL,
    CriticalPercent NUMERIC(5,2) NOT NULL,
    TemperatureMin NUMERIC(5,2),
    TemperatureMax NUMERIC(5,2)
);
