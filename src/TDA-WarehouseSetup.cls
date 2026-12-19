Class TDA.WarehouseSetup Extends %RegisteredObject
{
ClassMethod Initialize() As %Status
{
    Set statement="CREATE TABLE IF NOT EXISTS SC_Data.TDAWarehouseSetting (SettingKey VARCHAR(128) NOT NULL PRIMARY KEY, SettingValue NUMERIC(18,6), Unit VARCHAR(32) NOT NULL, Description VARCHAR(256) NOT NULL)"
    Set result=##class(%SQL.Statement).%ExecDirect(,statement)
    If result.%SQLCODE<0 { Write "WAREHOUSE_SCHEMA_ERROR ",result.%SQLCODE," ",result.%Message,! Quit $$$ERROR($$$GeneralError,result.%Message) }
    If ##class(Security.Roles).Exists("TDA_CONFIG_DEV") {
        Set result=##class(%SQL.Statement).%ExecDirect(,"GRANT SELECT, UPDATE ON SC_Data.TDAWarehouseSetting TO TDA_CONFIG_DEV")
        If result.%SQLCODE<0 { Write "WAREHOUSE_GRANT_ERROR ",result.%SQLCODE," ",result.%Message,! Quit $$$ERROR($$$GeneralError,result.%Message) }
    }
    Set status=$$$OK
    Try { Do ..Defaults() } Catch ex { Write "WAREHOUSE_DEFAULTS_ERROR ",ex.DisplayString(),! Set status=ex.AsStatus() }
    Quit status
}
ClassMethod Defaults() [ Language = python ]
{
    import importlib.util
    spec = importlib.util.spec_from_file_location('tda_warehouse_settings', '/opt/tda-python/TDA-WarehouseSettings.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.initialize()
}
}
