-- Migration a executer une seule fois si ces colonnes sont absentes.
-- Temperature en degres Celsius ; NULL signifie borne non renseignee.
ALTER TABLE SC_Data.HumidityPolicy ADD TemperatureMin NUMERIC(5,2);
ALTER TABLE SC_Data.HumidityPolicy ADD TemperatureMax NUMERIC(5,2);
