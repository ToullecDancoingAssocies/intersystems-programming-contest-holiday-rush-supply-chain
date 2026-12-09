/// Configuration explicite de l'application SEEKDATA de demonstration.
Class TDA.SetupSeekData Extends %RegisteredObject
{
ClassMethod Run() As %String
{
    Set original=$Namespace, result="TDA_SEEKDATA_SETUP_OK"
    Try {
        Set $Namespace="%SYS", app="/csp/sc/seekdata"
        If ##class(Security.Applications).Exists(app) {
            Set sc=##class(Security.Applications).Get(app,.existing)
            If $SYSTEM.Status.IsError(sc) Throw ##class(%Exception.StatusException).CreateFromStatus(sc)
            If (existing("NameSpace")'="SC")!(existing("DispatchClass")'="TDA.SEEKDATA")!(existing("AutheEnabled")'=64)!(existing("CSPZENEnabled")'=1)!($Get(existing("Resource"))'="")!($Get(existing("JWTAuthEnabled"))'=0) {
                Set result="TDA_SEEKDATA_SETUP_ERROR: application existante incompatible, configuration inchangee."
            }
        } Else {
            Set props("NameSpace")="SC",props("DispatchClass")="TDA.SEEKDATA"
            Set props("AutheEnabled")=64,props("CSPZENEnabled")=1
            Set sc=##class(Security.Applications).Create(app,.props)
            If $SYSTEM.Status.IsError(sc) Throw ##class(%Exception.StatusException).CreateFromStatus(sc)
        }
    } Catch ex {
        Set result="TDA_SEEKDATA_SETUP_ERROR: "_ex.DisplayString()
    }
    Set $Namespace=original
    Quit result
}
}
