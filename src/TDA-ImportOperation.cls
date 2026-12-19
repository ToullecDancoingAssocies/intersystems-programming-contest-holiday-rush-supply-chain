Class TDA.ImportOperation Extends Ens.BusinessOperation
{
Parameter INVOCATION = "Queue";

Method Import(pRequest As TDA.ImportRequest, Output pResponse As TDA.ImportResponse) As %Status
{
    Set pResponse=##class(TDA.ImportResponse).%New()
    Set pResponse.ResultJSON=..ImportPython(pRequest.Filename,pRequest.CSV)
    Quit $$$OK
}

ClassMethod ImportPython(filename As %String, csv As %Stream.Object) As %String [ Language = python ]
{
    import importlib.util
    spec = importlib.util.spec_from_file_location('tda_import_http', '/opt/tda-python/TDA-ImportationHttp.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.handle(filename, csv)
}

XData MessageMap
{
<MapItems>
  <MapItem MessageType="TDA.ImportRequest"><Method>Import</Method></MapItem>
</MapItems>
}
}
