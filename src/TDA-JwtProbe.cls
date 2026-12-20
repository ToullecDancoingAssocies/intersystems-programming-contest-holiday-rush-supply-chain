/// Endpoint de verification pour une application REST avec JWT natif IRIS.
Class TDA.JwtProbe Extends %CSP.REST
{

Parameter CONTENTTYPE = "application/json";

XData UrlMap
{
<Routes>
  <Route Url="/game-runs" Method="POST" Call="GameStart"/>
  <Route Url="/game-runs/:runId" Method="GET" Call="GetGameRun"/>
  <Route Url="/game-runs/:runId/settings" Method="GET" Call="GameSettings"/>
  <Route Url="/game-runs/:runId/employees" Method="GET" Call="GameEmployees"/>
  <Route Url="/game-runs/:runId/payroll" Method="GET" Call="GamePayroll"/>
  <Route Url="/game-runs/:runId/financials" Method="GET" Call="GameFinancials"/>
  <Route Url="/game-runs/:runId/profitability/check" Method="POST" Call="CheckProfitability"/>
  <Route Url="/game-runs/:runId/employees/:employeeId/shifts/:workDate" Method="GET" Call="GetEmployeeShift"/>
  <Route Url="/game-runs/:runId/employees/:employeeId/shifts/:workDate" Method="PUT" Call="PutEmployeeShift"/>
  <Route Url="/game-runs/:runId/attendance/:workDate" Method="GET" Call="GetAttendance"/>
  <Route Url="/game-runs/:runId/attendance/:workDate/:team" Method="POST" Call="ObserveAttendance"/>
  <Route Url="/game-runs/:runId/team-priorities" Method="GET" Call="GetTeamPriorities"/>
  <Route Url="/game-runs/:runId/team-priorities/:team" Method="PUT" Call="PutTeamPriority"/>
  <Route Url="/game-runs/:runId/warehouse-tasks" Method="GET" Call="ListWarehouseTasks"/>
  <Route Url="/game-runs/:runId/warehouse-tasks" Method="POST" Call="CreateWarehouseTask"/>
  <Route Url="/game-runs/:runId/warehouse-tasks/tick" Method="POST" Call="AdvanceWarehouseTasks"/>
  <Route Url="/game-runs/:runId/supplier-orders" Method="POST" Call="ScheduleSupplierOrder"/>
  <Route Url="/game-runs/:runId/supplier-orders/dispatch-due" Method="POST" Call="DispatchSupplierOrders"/>
  <Route Url="/game-runs/:runId/supplier-orders/process-arrivals" Method="POST" Call="ProcessSupplierArrivals"/>
  <Route Url="/game-runs/:runId/receiving/process" Method="POST" Call="ProcessInboundReceiving"/>
  <Route Url="/game-runs/:runId/environment-inspections/process" Method="POST" Call="ProcessEnvironmentInspection"/>
  <Route Url="/game-runs/:runId/preparations/process" Method="POST" Call="ProcessPreparation"/>
  <Route Url="/game-runs/:runId/packages" Method="GET" Call="ListPackages"/>
  <Route Url="/game-runs/:runId/carrier-requests" Method="POST" Call="ScheduleCarrierRequest"/>
  <Route Url="/game-runs/:runId/carrier-requests/dispatch-due" Method="POST" Call="DispatchCarrierRequests"/>
  <Route Url="/game-runs/:runId/carrier-requests/automatic" Method="POST" Call="AutomaticCarrierRequests"/>
  <Route Url="/game-runs/:runId/carrier-requests/process-arrivals" Method="POST" Call="ProcessCarrierArrivals"/>
  <Route Url="/game-runs/:runId/carrier-requests/process-handovers" Method="POST" Call="ProcessCarrierHandovers"/>
  <Route Url="/game-runs/:runId/carrier-requests/daily-warning/:workDate" Method="POST" Call="CarrierDailyWarning"/>
  <Route Url="/game-runs/:runId/orders" Method="POST" Call="GameOrder"/>
  <Route Url="/game-runs/:runId/orders" Method="GET" Call="GameOrders"/>
  <Route Url="/game-runs/:runId/orders/:orderId/pickup" Method="POST" Call="GamePickup"/>
  <Route Url="/alerts" Method="GET" Call="PollAlerts"/>
  <Route Url="/stock-overview" Method="GET" Call="StockOverview"/>
  <Route Url="/catalog" Method="GET" Call="Catalog"/>
  <Route Url="/reservations/reconcile" Method="POST" Call="ReconcileReservations"/>
  <Route Url="/environment-policies/:productId" Method="PUT" Call="PutEnvironmentPolicy"/>
  <Route Url="/environment-policies/:productId" Method="GET" Call="GetEnvironmentPolicy"/>
  <Route Url="/environment-readings" Method="POST" Call="PostEnvironmentReading"/>
  <Route Url="/environment-readings/batch" Method="POST" Call="PostEnvironmentReadingBatch"/>
  <Route Url="/environment-readings" Method="GET" Call="ListEnvironmentReadings"/>
  <Route Url="/inventory/expiration-check" Method="POST" Call="CheckInventoryExpiration"/>
  <Route Url="/inventory/:inventoryId/expiration" Method="PUT" Call="UpdateInventoryExpiration"/>
  <Route Url="/inventory/:inventoryId/expiration-loss" Method="POST" Call="ConfirmExpirationLoss"/>
  <Route Url="/inventory/:inventoryId/blocks" Method="GET" Call="GetInventoryBlocks"/>
  <Route Url="/auth-check" Method="GET" Call="AuthCheck"/>
  <Route Url="/importation" Method="POST" Call="Importation"/>
  <Route Url="/history/:year/:week" Method="GET" Call="History"/>
  <Route Url="/pickup-requests" Method="POST" Call="PickupRequests"/>
  <Route Url="/stockout-alerts" Method="POST" Call="StockoutAlerts"/>
  <Route Url="/next-expiring-lot/:productId/:asOf" Method="GET" Call="NextLot"/>
  <Route Url="/forecasts" Method="POST" Call="CreateForecast"/>
  <Route Url="/forecasts" Method="GET" Call="ListForecasts"/>
  <Route Url="/forecasts/:forecastId" Method="GET" Call="GetForecast"/>
  <Route Url="/receipts" Method="POST" Call="CreateReceipt"/>
  <Route Url="/receipts" Method="GET" Call="ListReceipts"/>
  <Route Url="/receipts/:receiptId" Method="GET" Call="GetReceipt"/>
  <Route Url="/references/:resource" Method="GET" Call="GetReference"/>
  <Route Url="/warehouse-settings" Method="GET" Call="WarehouseSettingsList"/>
  <Route Url="/warehouse-settings/:key" Method="PUT" Call="WarehouseSettingsUpdate"/>
</Routes>
}

ClassMethod PutEnvironmentPolicy(productId As %String) As %Status
{
    Quit ..EnvironmentRequest("policy",productId)
}

ClassMethod GetEnvironmentPolicy(productId As %String) As %Status
{
    Quit ..EnvironmentRequest("policy-get",productId)
}

ClassMethod PostEnvironmentReading() As %Status
{
    Quit ..EnvironmentRequest("reading","")
}

ClassMethod ListEnvironmentReadings() As %Status
{
    Quit ..EnvironmentRequest("readings",%request.Get("areaId"))
}

ClassMethod CheckInventoryExpiration() As %Status
{
    Quit ..EnvironmentRequest("expiration-check","")
}

ClassMethod UpdateInventoryExpiration(inventoryId As %String) As %Status
{
    Quit ..EnvironmentRequest("expiration-update",inventoryId)
}

ClassMethod ConfirmExpirationLoss(inventoryId As %String) As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    If $ZCONVERT($PIECE(%request.GetCgiEnv("CONTENT_TYPE", ""),";",1),"L")'="application/json" {
        Set %response.Status=415
        Write {"error":"Content-Type application/json required"}.%ToJSON()
        Quit $$$OK
    }
    If %request.Content.Size>4096 {
        Set %response.Status=413
        Write {"error":"Body too large"}.%ToJSON()
        Quit $$$OK
    }
    Set valid=1
    Try {
        Set input=##class(%DynamicObject).%FromJSON(%request.Content)
        If ('$IsObject(input)) || ('input.%IsA("%DynamicObject")) Set valid=0
    } Catch ex { Set valid=0 }
    If 'valid {
        Set %response.Status=400
        Write {"error":"JSON object required"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..ConfirmExpirationLossPython(inventoryId,input.%ToJSON()))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Expiration loss failed"}.%ToJSON()
    }
    Do ..LogRequest("POST","inventory/expiration-loss",inventoryId,+%response.Status,"SC_Data.InventoryLoss","","")
    Quit $$$OK
}

ClassMethod ConfirmExpirationLossPython(inventoryId As %String, body As %String) As %String [ Language = python ]
{
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location('tda_expiration_loss', '/opt/tda-python/TDA-ExpirationLoss.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return json.dumps(module.confirm(inventoryId, body))
}

ClassMethod GetInventoryBlocks(inventoryId As %String) As %Status
{
    Quit ..EnvironmentRequest("blocks",inventoryId)
}

ClassMethod PostEnvironmentReadingBatch() As %Status
{
    Quit ..EnvironmentRequest("reading-batch","")
}

ClassMethod EnvironmentRequest(action As %String, identifier As %String) As %Status [ Private ]
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Set body="{}", inputError=0
    If (action="policy") || (action="reading") || (action="reading-batch") || (action="expiration-check") || (action="expiration-update") {
        If $ZCONVERT($PIECE(%request.GetCgiEnv("CONTENT_TYPE", ""),";",1),"L")'="application/json" { Set inputError=415 }
        If %request.Content.Size>16384 { Set inputError=413 }
        If inputError=0 {
            Try {
                Set input=##class(%DynamicObject).%FromJSON(%request.Content)
                If ('$IsObject(input)) || ('input.%IsA("%DynamicObject")) { Throw ##class(%Exception.General).%New() }
                Set body=input.%ToJSON()
            } Catch ex { Set inputError=400 }
        }
    }
    If inputError {
        Set %response.Status=inputError
        Write {"error":"Invalid request body"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..EnvironmentPython(action,identifier,body,$Username))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Environment operation failed"}.%ToJSON()
    }
    Do ..LogRequest(%request.Method,"environment",identifier,+%response.Status,"","","")
    Quit $$$OK
}

ClassMethod EnvironmentPython(action As %String, identifier As %String, body As %String, user As %String) As %String [ Language = python ]
{
    import importlib.util
    spec = importlib.util.spec_from_file_location('tda_environment', '/opt/tda-python/TDA-Environment.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.handle(action, identifier, body, user)
}

ClassMethod Catalog() As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..CatalogPython())
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Catalog unavailable"}.%ToJSON()
    }
    Quit $$$OK
}

ClassMethod CatalogPython() As %String [ Language = python ]
{
    import importlib.util
    spec = importlib.util.spec_from_file_location('tda_catalog', '/opt/tda-python/TDA-Catalog.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.read()
}

ClassMethod StockOverview() As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..StockOverviewPython())
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Stock overview failed"}.%ToJSON()
    }
    Quit $$$OK
}

ClassMethod StockOverviewPython() As %String [ Language = python ]
{
    import importlib.util
    spec = importlib.util.spec_from_file_location('tda_stock_overview', '/opt/tda-python/TDA-StockOverview.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.read()
}

ClassMethod PollAlerts() As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..PollAlertsPython(%request.Get("type"),%request.Get("productId")))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Alert polling failed"}.%ToJSON()
    }
    Do ..LogRequest("GET","alerts","",+%response.Status,"","","")
    Quit $$$OK
}

ClassMethod ReconcileReservations() As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..ReconcileReservationsPython())
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Reservation reconciliation failed"}.%ToJSON()
    }
    Do ..LogRequest("POST","reservations/reconcile","",+%response.Status,"","","")
    Quit $$$OK
}

ClassMethod ReconcileReservationsPython() As %String [ Language = python ]
{
    import importlib.util
    spec = importlib.util.spec_from_file_location('tda_reservations', '/opt/tda-python/TDA-Reservations.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.reconcile_request()
}

ClassMethod PollAlertsPython(alertType As %String, productId As %String) As %String [ Language = python ]
{
    import importlib.util
    spec = importlib.util.spec_from_file_location('tda_alerts', '/opt/tda-python/TDA-Alerts.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.poll(alertType, productId)
}

ClassMethod WarehouseSettingsList() As %Status
{
    Quit ..WarehouseSettingsRequest("list","")
}

ClassMethod WarehouseSettingsUpdate(key As %String) As %Status
{
    Quit ..WarehouseSettingsRequest("update",key)
}

ClassMethod WarehouseSettingsRequest(action As %String, key As %String) As %Status [ Private ]
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    If (action="update") && ('$SYSTEM.Security.Check("TDA_CONFIG","USE")) {
        Set %response.Status=403
        Write {"error":"Developer configuration permission required"}.%ToJSON()
        Quit $$$OK
    }
    Set body="{}", inputError=0
    If action="update" {
        If $ZCONVERT($PIECE(%request.GetCgiEnv("CONTENT_TYPE", ""),";",1),"L")'="application/json" { Set inputError=415 }
        If %request.Content.Size>4096 { Set inputError=413 }
        If inputError=0 {
            Try {
                Set input=##class(%DynamicObject).%FromJSON(%request.Content)
                If ('$IsObject(input)) || ('input.%IsA("%DynamicObject")) { Throw ##class(%Exception.General).%New() }
                Set body=input.%ToJSON()
            } Catch ex { Set inputError=400 }
        }
    }
    If inputError {
        Set %response.Status=inputError
        Write {"error":"Invalid request body"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..WarehouseSettingsPython(action,key,body))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Warehouse settings operation failed"}.%ToJSON()
    }
    Do ..LogRequest(%request.Method,"warehouse-settings",key,+%response.Status,"","","")
    Quit $$$OK
}

ClassMethod WarehouseSettingsPython(action As %String, key As %String, body As %String) As %String [ Language = python ]
{
    import importlib.util, json
    spec = importlib.util.spec_from_file_location('tda_warehouse_settings', '/opt/tda-python/TDA-WarehouseSettings.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return json.dumps(module.read() if action == 'list' else module.update(key, body))
}

ClassMethod GameStart() As %Status
{
    Quit ..GameRequest("start","","")
}

ClassMethod GetGameRun(runId As %String) As %Status
{
    Quit ..GameRequest("details",runId,"")
}

ClassMethod GameSettings(runId As %String) As %Status
{
    Quit ..GameRequest("settings",runId,"")
}

ClassMethod GameEmployees(runId As %String) As %Status
{
    Quit ..GameRequest("employees",runId,"")
}

ClassMethod CheckProfitability(runId As %String) As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..ProfitabilityCheckPython(runId))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Profitability comparison failed"}.%ToJSON()
    }
    Quit $$$OK
}

ClassMethod ProfitabilityCheckPython(runId As %String) As %String [ Language = python ]
{
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location('tda_profit_check', '/opt/tda-python/TDA-ProfitabilityCheck.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return json.dumps(module.process(runId))
}

ClassMethod GameFinancials(runId As %String) As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..FinancialsPython(runId,%request.Get("fromDate"),%request.Get("toDate")))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Financial calculation failed"}.%ToJSON()
    }
    Quit $$$OK
}

ClassMethod FinancialsPython(runId As %String, fromDate As %String, toDate As %String) As %String [ Language = python ]
{
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location('tda_financials', '/opt/tda-python/TDA-Financials.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return json.dumps(module.read_consistent(runId, fromDate, toDate))
}

ClassMethod GamePayroll(runId As %String) As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..PayrollPython(runId))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Payroll calculation failed"}.%ToJSON()
    }
    Quit $$$OK
}

ClassMethod PayrollPython(runId As %String) As %String [ Language = python ]
{
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location('tda_payroll', '/opt/tda-python/TDA-Payroll.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return json.dumps(module.read(runId))
}

ClassMethod GetAttendance(runId As %String, workDate As %String) As %Status
{
    Quit ..Attendance("get",runId,workDate,"")
}

ClassMethod ObserveAttendance(runId As %String, workDate As %String, team As %String) As %Status
{
    Quit ..Attendance("process",runId,workDate,team)
}

ClassMethod Attendance(action As %String, runId As %String, workDate As %String, team As %String) As %Status [ Private ]
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..AttendancePython(action,runId,workDate,team))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Attendance operation failed"}.%ToJSON()
    }
    Quit $$$OK
}

ClassMethod AttendancePython(action As %String, runId As %String, workDate As %String, team As %String) As %String [ Language = python ]
{
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location('tda_attendance', '/opt/tda-python/TDA-Attendance.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return json.dumps(module.get(runId, workDate) if action == 'get' else module.process(runId, workDate, team))
}

ClassMethod GetTeamPriorities(runId As %String) As %Status
{
    Quit ..TeamPriority("get",runId,"")
}

ClassMethod PutTeamPriority(runId As %String, team As %String) As %Status
{
    Quit ..TeamPriority("put",runId,team)
}

ClassMethod TeamPriority(action As %String, runId As %String, team As %String) As %Status [ Private ]
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Set body="{}",inputError=0
    If action="put" {
        If $ZCONVERT($PIECE(%request.GetCgiEnv("CONTENT_TYPE", ""),";",1),"L")'="application/json" Set inputError=415
        If %request.Content.Size>4096 Set inputError=413
        If inputError=0 {
            Try {
                Set input=##class(%DynamicObject).%FromJSON(%request.Content)
                If ('$IsObject(input)) || ('input.%IsA("%DynamicObject")) { Throw ##class(%Exception.General).%New() }
                Set body=input.%ToJSON()
            } Catch ex { Set inputError=400 }
        }
    }
    If inputError {
        Set %response.Status=inputError
        Write {"error":"Invalid request body"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..TeamPriorityPython(action,runId,team,body,$Username))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Team priority operation failed"}.%ToJSON()
    }
    Quit $$$OK
}

ClassMethod TeamPriorityPython(action As %String, runId As %String, team As %String, body As %String, user As %String) As %String [ Language = python ]
{
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location('tda_team_priority', '/opt/tda-python/TDA-TeamPriority.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return json.dumps(module.handle(action, runId, team, body, user))
}

ClassMethod ListWarehouseTasks(runId As %String) As %Status
{
    Quit ..WarehouseTaskRequest("list",runId)
}

ClassMethod CreateWarehouseTask(runId As %String) As %Status
{
    Quit ..WarehouseTaskRequest("create",runId)
}

ClassMethod AdvanceWarehouseTasks(runId As %String) As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..AdvanceWarehouseTasksPython(runId))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Warehouse task scheduling failed"}.%ToJSON()
    }
    Quit $$$OK
}

ClassMethod AdvanceWarehouseTasksPython(runId As %String) As %String [ Language = python ]
{
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location('tda_work_scheduler', '/opt/tda-python/TDA-WorkScheduler.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return json.dumps(module.tick(runId))
}

ClassMethod WarehouseTaskRequest(action As %String, runId As %String) As %Status [ Private ]
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    If (action="create") && ('$SYSTEM.Security.Check("TDA_CONFIG","USE")) {
        Set %response.Status=403
        Write {"error":"Developer configuration permission required"}.%ToJSON()
        Quit $$$OK
    }
    Set body="{}",inputError=0
    If action="create" {
        If $ZCONVERT($PIECE(%request.GetCgiEnv("CONTENT_TYPE", ""),";",1),"L")'="application/json" Set inputError=415
        If %request.Content.Size>8192 Set inputError=413
        If inputError=0 {
            Try {
                Set input=##class(%DynamicObject).%FromJSON(%request.Content)
                If ('$IsObject(input)) || ('input.%IsA("%DynamicObject")) { Throw ##class(%Exception.General).%New() }
                Set body=input.%ToJSON()
            } Catch ex { Set inputError=400 }
        }
    }
    If inputError {
        Set %response.Status=inputError
        Write {"error":"Invalid request body"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..WarehouseTaskPython(action,runId,body))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Warehouse task operation failed"}.%ToJSON()
    }
    Quit $$$OK
}

ClassMethod WarehouseTaskPython(action As %String, runId As %String, body As %String) As %String [ Language = python ]
{
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location('tda_warehouse_tasks', '/opt/tda-python/TDA-WarehouseTasks.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return json.dumps(module.list_tasks(runId) if action == 'list' else module.create(runId, body))
}

ClassMethod ScheduleSupplierOrder(runId As %String) As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    If $ZCONVERT($PIECE(%request.GetCgiEnv("CONTENT_TYPE", ""),";",1),"L")'="application/json" {
        Set %response.Status=415
        Write {"error":"Content-Type application/json required"}.%ToJSON()
        Quit $$$OK
    }
    If %request.Content.Size>8192 {
        Set %response.Status=413
        Write {"error":"Body too large"}.%ToJSON()
        Quit $$$OK
    }
    Set valid=1
    Try {
        Set input=##class(%DynamicObject).%FromJSON(%request.Content)
        If ('$IsObject(input)) || ('input.%IsA("%DynamicObject")) Set valid=0
    } Catch ex { Set valid=0 }
    If 'valid {
        Set %response.Status=400
        Write {"error":"JSON object required"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..ScheduleSupplierOrderPython(runId,input.%ToJSON(),$Username))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Supplier order scheduling failed"}.%ToJSON()
    }
    Quit $$$OK
}

ClassMethod ScheduleSupplierOrderPython(runId As %String, body As %String, user As %String) As %String [ Language = python ]
{
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location('tda_supplier_orders', '/opt/tda-python/TDA-SupplierOrders.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return json.dumps(module.schedule(runId, body, user))
}

ClassMethod DispatchSupplierOrders(runId As %String) As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..DispatchSupplierOrdersPython(runId))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Supplier dispatch failed"}.%ToJSON()
    }
    Quit $$$OK
}

ClassMethod DispatchSupplierOrdersPython(runId As %String) As %String [ Language = python ]
{
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location('tda_supplier_dispatch', '/opt/tda-python/TDA-SupplierDispatch.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return json.dumps(module.dispatch(runId))
}

ClassMethod ProcessSupplierArrivals(runId As %String) As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..ProcessSupplierArrivalsPython(runId))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Supplier arrival failed"}.%ToJSON()
    }
    Quit $$$OK
}

ClassMethod ProcessSupplierArrivalsPython(runId As %String) As %String [ Language = python ]
{
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location('tda_supplier_arrival', '/opt/tda-python/TDA-SupplierArrival.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return json.dumps(module.process(runId))
}

ClassMethod ProcessPreparation(runId As %String) As %Status
{
    Quit ..PreparationRequest("process",runId)
}

ClassMethod ListPackages(runId As %String) As %Status
{
    Quit ..PreparationRequest("list",runId)
}

ClassMethod PreparationRequest(action As %String, runId As %String) As %Status [ Private ]
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..PreparationPython(action,runId))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Preparation operation failed"}.%ToJSON()
    }
    Quit $$$OK
}

ClassMethod PreparationPython(action As %String, runId As %String) As %String [ Language = python ]
{
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location('tda_preparation', '/opt/tda-python/TDA-Preparation.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return json.dumps(module.list_packages(runId) if action == 'list' else module.process(runId))
}

ClassMethod ProcessEnvironmentInspection(runId As %String) As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..EnvironmentInspectionPython(runId))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Environmental inspection failed"}.%ToJSON()
    }
    Quit $$$OK
}

ClassMethod EnvironmentInspectionPython(runId As %String) As %String [ Language = python ]
{
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location('tda_environment_inspection', '/opt/tda-python/TDA-EnvironmentInspection.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return json.dumps(module.process(runId))
}

ClassMethod ProcessInboundReceiving(runId As %String) As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..InboundReceivingPython(runId))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Receiving workflow failed"}.%ToJSON()
    }
    Quit $$$OK
}

ClassMethod InboundReceivingPython(runId As %String) As %String [ Language = python ]
{
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location('tda_inbound_flow', '/opt/tda-python/TDA-InboundFlow.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return json.dumps(module.process(runId))
}

ClassMethod ScheduleCarrierRequest(runId As %String) As %Status
{
    Quit ..CarrierRequest("schedule",runId)
}

ClassMethod DispatchCarrierRequests(runId As %String) As %Status
{
    Quit ..CarrierRequest("dispatch",runId)
}

ClassMethod ProcessCarrierArrivals(runId As %String) As %Status
{
    Quit ..CarrierRequest("arrive",runId)
}

ClassMethod AutomaticCarrierRequests(runId As %String) As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..AutomaticCarrierPython(runId))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Automatic carrier request failed"}.%ToJSON()
    }
    Quit $$$OK
}

ClassMethod AutomaticCarrierPython(runId As %String) As %String [ Language = python ]
{
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location('tda_auto_carrier', '/opt/tda-python/TDA-AutomaticCarriers.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return json.dumps(module.process(runId))
}

ClassMethod ProcessCarrierHandovers(runId As %String) As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..CarrierHandoverPython(runId))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Carrier handover failed"}.%ToJSON()
    }
    Quit $$$OK
}

ClassMethod CarrierHandoverPython(runId As %String) As %String [ Language = python ]
{
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location('tda_carrier_handover', '/opt/tda-python/TDA-CarrierHandover.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return json.dumps(module.process(runId))
}

ClassMethod CarrierDailyWarning(runId As %String, workDate As %String) As %Status
{
    Quit ..CarrierRequest("warning",runId,workDate)
}

ClassMethod CarrierRequest(action As %String, runId As %String, workDate As %String = "") As %Status [ Private ]
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Set body="{}",inputError=0
    If action="schedule" {
        If $ZCONVERT($PIECE(%request.GetCgiEnv("CONTENT_TYPE", ""),";",1),"L")'="application/json" Set inputError=415
        If %request.Content.Size>8192 Set inputError=413
        If inputError=0 {
            Try {
                Set input=##class(%DynamicObject).%FromJSON(%request.Content)
                If ('$IsObject(input)) || ('input.%IsA("%DynamicObject")) { Throw ##class(%Exception.General).%New() }
                Set body=input.%ToJSON()
            } Catch ex { Set inputError=400 }
        }
    }
    If inputError {
        Set %response.Status=inputError
        Write {"error":"Invalid request body"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..CarrierRequestPython(action,runId,body,workDate))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Carrier request failed"}.%ToJSON()
    }
    Quit $$$OK
}

ClassMethod CarrierRequestPython(action As %String, runId As %String, body As %String, workDate As %String) As %String [ Language = python ]
{
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location('tda_carrier_requests', '/opt/tda-python/TDA-CarrierRequests.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return json.dumps(module.schedule(runId, body) if action == 'schedule' else module.arrive(runId) if action == 'arrive' else module.daily_warning(runId, workDate) if action == 'warning' else module.dispatch(runId))
}

ClassMethod GetEmployeeShift(runId As %String, employeeId As %String, workDate As %String) As %Status
{
    Quit ..EmployeeShift("get",runId,employeeId,workDate)
}

ClassMethod PutEmployeeShift(runId As %String, employeeId As %String, workDate As %String) As %Status
{
    Quit ..EmployeeShift("put",runId,employeeId,workDate)
}

ClassMethod EmployeeShift(action As %String, runId As %String, employeeId As %String, workDate As %String) As %Status [ Private ]
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Set body="{}",inputError=0
    If action="put" {
        If $ZCONVERT($PIECE(%request.GetCgiEnv("CONTENT_TYPE", ""),";",1),"L")'="application/json" Set inputError=415
        If %request.Content.Size>4096 Set inputError=413
        If inputError=0 {
            Try {
                Set input=##class(%DynamicObject).%FromJSON(%request.Content)
                If ('$IsObject(input)) || ('input.%IsA("%DynamicObject")) { Throw ##class(%Exception.General).%New() }
                Set body=input.%ToJSON()
            } Catch ex { Set inputError=400 }
        }
    }
    If inputError {
        Set %response.Status=inputError
        Write {"error":"Invalid request body"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..EmployeeShiftPython(action,runId,employeeId,workDate,body))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Employee shift operation failed"}.%ToJSON()
    }
    Quit $$$OK
}

ClassMethod EmployeeShiftPython(action As %String, runId As %String, employeeId As %String, workDate As %String, body As %String) As %String [ Language = python ]
{
    import importlib.util
    import json
    spec = importlib.util.spec_from_file_location('tda_staff', '/opt/tda-python/TDA-Staff.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return json.dumps(module.handle(action, runId, employeeId, workDate, body))
}

ClassMethod GameOrder(runId As %String) As %Status
{
    Quit ..GameRequest("order",runId,"")
}

ClassMethod GameOrders(runId As %String) As %Status
{
    Quit ..GameRequest("list",runId,"")
}

ClassMethod GamePickup(runId As %String, orderId As %String) As %Status
{
    Quit ..GameRequest("pickup",runId,orderId)
}

ClassMethod GameRequest(action As %String, runId As %String, orderId As %String) As %Status [ Private ]
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Set body="{}"
    Set inputError=0
    If (action="start") || (action="order") {
        If $ZCONVERT($PIECE(%request.GetCgiEnv("CONTENT_TYPE", ""),";",1),"L")'="application/json" {
            Set inputError=415
        }
        If %request.Content.Size>65536 {
            Set inputError=413
        }
        If inputError=0 {
        Try {
            Set input=##class(%DynamicObject).%FromJSON(%request.Content)
            If ('$IsObject(input)) || ('input.%IsA("%DynamicObject")) { Throw ##class(%Exception.General).%New() }
            Set body=input.%ToJSON()
        } Catch ex {
            Set inputError=400
        }
        }
    }
    If inputError {
        Set %response.Status=inputError
        Write {"error":"Invalid request body"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..GamePython(action,runId,orderId,body,$Username))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Game operation failed"}.%ToJSON()
    }
    Do ..LogRequest(%request.Method,"game-runs",runId,+%response.Status,"","","")
    Quit $$$OK
}

ClassMethod GamePython(action As %String, runId As %String, orderId As %String, body As %String, user As %String) As %String [ Language = python ]
{
    import importlib.util
    spec = importlib.util.spec_from_file_location('tda_game_api', '/opt/tda-python/TDA-GameApi.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.handle(action, runId, orderId, body, user)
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

/// A single endpoint serves both current and past ISO years.
ClassMethod History(year As %String, week As %String) As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..HistoryPython(year,week))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"History query failed"}.%ToJSON()
    }
    Do ..LogRequest("GET", "history", year_"/"_week, +%response.Status, "", "", "")
    Quit $$$OK
}

ClassMethod HistoryPython(year As %String, week As %String) As %String [ Language = python ]
{
    import importlib.util
    spec = importlib.util.spec_from_file_location('tda_demo', '/opt/tda-python/TDA-DemoData.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.get_history(year, week)
}

ClassMethod NextLot(productId As %String, asOf As %String) As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..NextLotPython(productId,asOf,%request.Get("purpose")))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Inventory query failed"}.%ToJSON()
    }
    Do ..LogRequest("GET", "next-expiring-lot", productId, +%response.Status, "", "", "")
    Quit $$$OK
}

ClassMethod NextLotPython(productId As %String, asOf As %String, purpose As %String) As %String [ Language = python ]
{
    import importlib.util
    spec = importlib.util.spec_from_file_location('tda_warehouse_read', '/opt/tda-python/TDA-WarehouseRead.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.next_lot(productId, asOf, purpose)
}

ClassMethod CreateForecast() As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    If $ZCONVERT($PIECE(%request.GetCgiEnv("CONTENT_TYPE", ""),";",1),"L")'="application/json" {
        Set %response.Status=415
        Write {"error":"Content-Type application/json required"}.%ToJSON()
        Quit $$$OK
    }
    If %request.Content.Size>65536 {
        Set %response.Status=413
        Write {"error":"Body exceeds 65536 bytes"}.%ToJSON()
        Quit $$$OK
    }
    Set valid=1
    Try {
        Set input=##class(%DynamicObject).%FromJSON(%request.Content)
        If ('$IsObject(input)) || ('input.%IsA("%DynamicObject")) Set valid=0
    } Catch ex {
        Set valid=0
    }
    If 'valid {
        Set %response.Status=400
        Write {"error":"JSON object required"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..ForecastPython("create",input.%ToJSON(),$Username))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Forecast creation failed"}.%ToJSON()
    }
    Do ..LogRequest("POST", "forecasts", "", +%response.Status, "SC_Data.TDAForecastDecision", "", "")
    Quit $$$OK
}

ClassMethod GetForecast(forecastId As %String) As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..ForecastPython("get",forecastId,$Username))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Forecast query failed"}.%ToJSON()
    }
    Do ..LogRequest("GET", "forecasts", forecastId, +%response.Status, "", "", "")
    Quit $$$OK
}

ClassMethod ListForecasts() As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..ForecastPython("list","",$Username))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Forecast listing failed"}.%ToJSON()
    }
    Do ..LogRequest("GET", "forecasts", "", +%response.Status, "", "", "")
    Quit $$$OK
}

ClassMethod ForecastPython(action As %String, payload As %String, user As %String) As %String [ Language = python ]
{
    import importlib.util
    spec = importlib.util.spec_from_file_location('tda_forecast', '/opt/tda-python/TDA-Forecast.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if action == 'create':
        return module.create(payload, user)
    if action == 'list':
        return module.list_forecasts()
    return module.get(payload)
}

ClassMethod CreateReceipt() As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    If $ZCONVERT($PIECE(%request.GetCgiEnv("CONTENT_TYPE", ""),";",1),"L")'="application/json" {
        Set %response.Status=415
        Write {"error":"Content-Type application/json required"}.%ToJSON()
        Quit $$$OK
    }
    If %request.Content.Size>65536 {
        Set %response.Status=413
        Write {"error":"Body exceeds 65536 bytes"}.%ToJSON()
        Quit $$$OK
    }
    Set valid=1
    Try {
        Set input=##class(%DynamicObject).%FromJSON(%request.Content)
        If ('$IsObject(input)) || ('input.%IsA("%DynamicObject")) Set valid=0
    } Catch ex {
        Set valid=0
    }
    If 'valid {
        Set %response.Status=400
        Write {"error":"JSON object required"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..ReceiptPython("create",input.%ToJSON(),$Username))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Receipt creation failed"}.%ToJSON()
    }
    Do ..LogRequest("POST", "receipts", "", +%response.Status, "SC_Data.TDAGoodsReceipt", "", "")
    Quit $$$OK
}

ClassMethod GetReceipt(receiptId As %String) As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..ReceiptPython("get",receiptId,$Username))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Receipt query failed"}.%ToJSON()
    }
    Do ..LogRequest("GET", "receipts", receiptId, +%response.Status, "", "", "")
    Quit $$$OK
}

ClassMethod ReceiptPython(action As %String, payload As %String, user As %String) As %String [ Language = python ]
{
    import importlib.util
    spec = importlib.util.spec_from_file_location('tda_receipt', '/opt/tda-python/TDA-Receipt.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if action == 'create':
        return module.create(payload, user)
    if action == 'list':
        return module.list_receipts()
    return module.get(payload)
}

ClassMethod ListReceipts() As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..ReceiptPython("list","",$Username))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Receipt listing failed"}.%ToJSON()
    }
    Do ..LogRequest("GET", "receipts", "", +%response.Status, "", "", "")
    Quit $$$OK
}

ClassMethod GetReference(resource As %String) As %Status
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..ReferencePython(resource))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Reference query failed"}.%ToJSON()
    }
    Do ..LogRequest("GET", "references", resource, +%response.Status, "", "", "")
    Quit $$$OK
}

ClassMethod ReferencePython(resource As %String) As %String [ Language = python ]
{
    import importlib.util
    spec = importlib.util.spec_from_file_location('tda_warehouse_read', '/opt/tda-python/TDA-WarehouseRead.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.reference(resource)
}

ClassMethod PickupRequests() As %Status
{
    Quit ..OperationalRequest("PICKUP")
}

ClassMethod StockoutAlerts() As %Status
{
    Quit ..OperationalRequest("STOCKOUT")
}

ClassMethod OperationalRequest(kind As %String) As %Status [ Private ]
{
    Set %response.ContentType="application/json"
    If '$SYSTEM.Security.Check("TDA_API","USE") {
        Set %response.Status=403
        Write {"error":"Access denied"}.%ToJSON()
        Quit $$$OK
    }
    If $ZCONVERT($PIECE(%request.GetCgiEnv("CONTENT_TYPE", ""),";",1),"L")'="application/json" {
        Set %response.Status=415
        Write {"error":"Content-Type application/json required"}.%ToJSON()
        Quit $$$OK
    }
    If %request.Content.Size>8192 {
        Set %response.Status=413
        Write {"error":"Body exceeds 8192 bytes"}.%ToJSON()
        Quit $$$OK
    }
    Set valid=1
    Try {
        Set input=##class(%DynamicObject).%FromJSON(%request.Content)
        If ('$IsObject(input)) || ('input.%IsA("%DynamicObject")) Set valid=0
    } Catch ex {
        Set valid=0
    }
    If 'valid {
        Set %response.Status=400
        Write {"error":"JSON object required"}.%ToJSON()
        Quit $$$OK
    }
    Try {
        Set output=##class(%DynamicObject).%FromJSON(..OperationalRequestPython(kind,input.%ToJSON()))
        Set %response.Status=output.%Get("http_status")
        Do output.%Remove("http_status")
        Write output.%ToJSON()
    } Catch ex {
        Set %response.Status=500
        Write {"error":"Unable to record simulated request"}.%ToJSON()
    }
    Do ..LogRequest("POST", kind, "", +%response.Status, "SC_Data.TDAOperationalRequest", "", "")
    Quit $$$OK
}

ClassMethod OperationalRequestPython(kind As %String, body As %String) As %String [ Language = python ]
{
    import importlib.util
    spec = importlib.util.spec_from_file_location('tda_demo', '/opt/tda-python/TDA-DemoData.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.receive_operational_request(kind, body)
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
        If $Get(^TDA.Config("ImportViaProduction"))=1 {
            Set result=##class(TDA.ImportGateway).Execute(filename,csv)
        } Else {
            Set result=..ImportPython(filename,csv)
        }
        Set output=##class(%DynamicObject).%FromJSON(result)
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
