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
    Write body.%ToJSON()
    Quit $$$OK
}

ClassMethod Importation() As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Acces refuse"}.%ToJSON()
        Quit $$$OK
    }
    If $ZCONVERT($PIECE(%request.GetCgiEnv("CONTENT_TYPE", ""),";",1),"L")'="application/json" {
        Set %response.Status=415
        Write {"error":"Content-Type application/json requis"}.%ToJSON()
        Quit $$$OK
    }
    If %request.Content.Size>5242880 {
        Set %response.Status=413
        Write {"error":"Corps limite a 5 Mio"}.%ToJSON()
        Quit $$$OK
    }
    Set valid=1
    Try {
        Set input=##class(%DynamicObject).%FromJSON(%request.Content)
        If input.%GetTypeOf("filename")'="string" || input.%GetTypeOf("csv")'="string" {
            Set valid=0
        } Else {
            Set filename=input.%Get("filename"),csv=input.%Get("csv",,"stream")
        }
    } Catch ex {
        Set valid=0
    }
    If 'valid {
        Set %response.Status=400
        Write {"error":"JSON invalide ou champs filename et csv absents"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..ImportPython(filename,csv))
        Set %response.Status=output.http_status
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Erreur interne d'importation"}.%ToJSON()
    }
    Quit $$$OK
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
