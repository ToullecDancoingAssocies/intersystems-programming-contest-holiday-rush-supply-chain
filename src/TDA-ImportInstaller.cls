/// Add TDA import components to the currently running production.
/// The caller must review other pending production changes before UpdateProduction.
Class TDA.ImportInstaller Extends %RegisteredObject
{
ClassMethod Configure(production As %String) As %Status
{
    If production="" Quit $$$ERROR($$$GeneralError,"Production name is required")
    Set active=##class(Ens.Director).GetActiveProductionName()
    If active'=production Quit $$$ERROR($$$GeneralError,"Requested production is not active in this namespace")
    Set prod=##class(Ens.Config.Production).%OpenId(production)
    If '$IsObject(prod) Quit $$$ERROR($$$GeneralError,"Production configuration not found")
    Set status=$$$OK
    For i=1:1:2 {
        Set name=$Select(i=1:"TDA.ImportService",1:"TDA.ImportOperation")
        Set class=$Select(i=1:"TDA.ImportBusinessService",1:"TDA.ImportOperation")
        Set existing=prod.FindItemByConfigName(name)
        If $IsObject(existing) {
            If (existing.ClassName'=class) || ('existing.Enabled) || (existing.PoolSize'=$Select(i=1:0,1:1)) { Set status=$$$ERROR($$$GeneralError,"Conflicting component configuration for "_name) Quit }
        }
    }
    If $$$ISERR(status) Quit status
    TSTART
    Try {
        For i=1:1:2 {
            Set name=$Select(i=1:"TDA.ImportService",1:"TDA.ImportOperation")
            Set class=$Select(i=1:"TDA.ImportBusinessService",1:"TDA.ImportOperation")
            Set existing=prod.FindItemByConfigName(name)
            If '$IsObject(existing) {
                Set item=##class(Ens.Config.Item).%New()
                Set item.Name=name,item.ClassName=class,item.Category="TDA",item.Enabled=1,item.PoolSize=$Select(i=1:0,1:1)
                Set status=prod.Items.Insert(item)
                If $$$ISERR(status) Throw ##class(%Exception.StatusException).CreateFromStatus(status)
            }
        }
        Set status=prod.%Save()
        If $$$ISERR(status) Throw ##class(%Exception.StatusException).CreateFromStatus(status)
        TCOMMIT
    } Catch ex {
        TROLLBACK
        Set status=ex.AsStatus()
    }
    Quit status
}
}
