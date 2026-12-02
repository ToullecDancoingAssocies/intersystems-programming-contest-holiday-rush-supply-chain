/// Endpoint de verification pour une application REST avec JWT natif IRIS.
Class TDA.JwtProbe Extends %CSP.REST
{

Parameter CONTENTTYPE = "application/json";

XData UrlMap
{
<Routes>
  <Route Url="/auth-check" Method="GET" Call="AuthCheck"/>
  <Route Url="/importation" Method="POST" Call="Importation"/>
</Routes>
}

ClassMethod AuthCheck() As %Status
{
    Set %response.ContentType = "application/json"
    Set body = ##class(%DynamicObject).%New()
    Set body.status = "authenticated"
    Set body.namespace = $Namespace
    Set body.user = $Username
    Do ..LogRequest("GET", "auth-check", %request.GetCgiEnv("QUERY_STRING", ""), 200, "", "", "")
    Write body.%ToJSON()
    Quit $$$OK
}

ClassMethod Importation() As %Status
{
    Set %response.ContentType="application/json"
    Set filename="",table="",count="",integration="failed"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Do ..LogRequest("POST", "importation", "", 403, "", "", "failed")
        Write {"error":"Acces refuse"}.%ToJSON()
        Quit $$$OK
    }
    If $ZCONVERT($PIECE(%request.GetCgiEnv("CONTENT_TYPE", ""),";",1),"L")'="application/json" {
        Set %response.Status=415
        Do ..LogRequest("POST", "importation", "", 415, "", "", "failed")
        Write {"error":"Content-Type application/json requis"}.%ToJSON()
        Quit $$$OK
    }
    If %request.Content.Size>5242880 {
        Set %response.Status=413
        Do ..LogRequest("POST", "importation", "", 413, "", "", "failed")
        Write {"error":"Corps limite a 5 Mio"}.%ToJSON()
        Quit $$$OK
    }
    Set valid=1
    Try {
        Set input=##class(%DynamicObject).%FromJSON(%request.Content)
        If (input.%GetTypeOf("filename")'="string") || (input.%GetTypeOf("csv")'="string") {
            Set valid=0
        } Else {
            Set filename=input.%Get("filename"),csv=input.%Get("csv",,"stream")
        }
    } Catch ex {
        Set valid=0
    }
    If 'valid {
        Set %response.Status=400
        Do ..LogRequest("POST", "importation", "", 400, "", "", "failed")
        Write {"error":"JSON invalide ou champs filename et csv absents"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..ImportPython(filename,csv))
        Set %response.Status=output.%Get("http_status")
        Set table=output.%Get("_table"),count=output.%Get("_record_count")
        Set integration=output.%Get("_integration_status")
        If integration="",%response.Status=200 Set integration="imported"
        If integration="" Set integration="failed"
        Do output.%Remove("_table"),output.%Remove("_record_count"),output.%Remove("_integration_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Erreur interne d'importation"}.%ToJSON()
    }
    Do ..LogRequest("POST", "importation", filename, +%response.Status, table, count, integration)
    Quit $$$OK
}

/// Les erreurs de journalisation ne doivent pas modifier la reponse HTTP.
ClassMethod LogRequest(method As %String, endpoint As %String, parameters As %String, httpStatus As %Integer, table As %String, recordCount As %String, integration As %String)
{
    Try {
        Do ..LogPython(method, endpoint, parameters, httpStatus, table, recordCount, integration, $Username, %request.GetCgiEnv("QUERY_STRING", ""))
    } Catch ex {
        Set ignored=ex.DisplayString()
    }
}

ClassMethod LogPython(method As %String, endpoint As %String, parameters As %String, httpStatus As %Integer, table As %String, recordCount As %String, integration As %String, user As %String, query As %String) [ Language = python ]
{
    import importlib.util
    spec = importlib.util.spec_from_file_location('tda_api_log', '/opt/tda-python/TDA-ApiLog.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.log_request(method, endpoint, parameters, httpStatus, table, recordCount, integration, user, query)
}

ClassMethod ImportPython(filename As %String, csv As %Stream.Object) As %String [ Language = python ]
{
    import importlib.util
    from pathlib import Path
    path = Path('/opt/tda-python/TDA-ImportationHttp.py')
    spec = importlib.util.spec_from_file_location('tda_import_http', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.handle(filename, csv)
}

}
