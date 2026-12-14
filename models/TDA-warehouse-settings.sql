-- Configuration defaults for test scenarios. A NULL value means not calibrated.
CREATE TABLE IF NOT EXISTS SC_Data.TDAWarehouseSetting (
    SettingKey VARCHAR(128) NOT NULL PRIMARY KEY,
    SettingValue NUMERIC(18,6),
    Unit VARCHAR(32) NOT NULL,
    Description VARCHAR(256) NOT NULL
);
