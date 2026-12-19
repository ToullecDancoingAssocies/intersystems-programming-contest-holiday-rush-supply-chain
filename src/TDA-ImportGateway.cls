/// Synchronous bridge from an authenticated REST request to the active production.
Class TDA.ImportGateway Extends %RegisteredObject
{
ClassMethod Execute(filename As %String, csv As %Stream.Object) As %String
{
    Set unavailable={"http_status":503,"error":"Import production unavailable"}
    Set status=##class(Ens.Director).CreateBusinessService("TDA.ImportService",.service)
    If $$$ISERR(status) Quit unavailable.%ToJSON()
    Set req=##class(TDA.ImportRequest).%New(),req.Filename=filename
    Set req.CSV=##class(%Stream.GlobalCharacter).%New()
    Do csv.Rewind()
    Set status=req.CSV.CopyFrom(csv)
    If $$$ISERR(status) Quit unavailable.%ToJSON()
    Set status=service.ProcessInput(req,.response)
    If $$$ISERR(status) || ('$IsObject(response)) Quit unavailable.%ToJSON()
    Quit response.ResultJSON
}
}
