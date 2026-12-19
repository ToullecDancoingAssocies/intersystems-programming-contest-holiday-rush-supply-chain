<# Install and activate the TDA import components in an already running IRIS production. #>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [string]$ContainerName = 'holiday-rush-iris-serveur',
    [string]$InstanceName = 'IRIS',
    [ValidatePattern('^[A-Za-z][A-Za-z0-9.]*$')]
    [string]$ProductionName = 'SC.Core.BP.SCDefaultProduction'
)
$ErrorActionPreference = 'Stop'
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Docker is required.' }
if (-not $PSCmdlet.ShouldProcess("$ContainerName / SC / $ProductionName", 'install and activate the import production components')) { return }
function Invoke-Iris([string[]]$Commands) {
    $result = @($Commands + 'HALT' | & docker exec -i $ContainerName iris session $InstanceName -U SC 2>&1)
    $result | ForEach-Object { Write-Host $_ }
    if ($LASTEXITCODE -ne 0) { throw 'IRIS session failed.' }
    return ,$result
}
$status = Invoke-Iris @('WRITE "ACTIVE=",##class(Ens.Director).GetActiveProductionName(),!', 'WRITE "NEEDS_UPDATE=",##class(Ens.Director).ProductionNeedsUpdate(),!')
if (-not ($status -match ('ACTIVE=' + [regex]::Escape($ProductionName) + '\s*$'))) { throw 'The requested production is not active.' }
if (-not ($status -match 'NEEDS_UPDATE=0\s*$')) { throw 'The active production already has pending changes; review them before applying this update.' }
$files = @('TDA-ImportRequest.cls','TDA-ImportResponse.cls','TDA-ImportBusinessService.cls','TDA-ImportOperation.cls','TDA-ImportGateway.cls','TDA-ImportInstaller.cls','TDA-JwtProbe.cls')
$commands = @()
for ($i=0; $i -lt $files.Count; $i++) {
    $commands += 'SET sc=$SYSTEM.OBJ.Load("/opt/tda-python/' + $files[$i] + '","ck") WRITE "LOAD_' + $i + '=",$SYSTEM.Status.IsOK(sc)," ",$SYSTEM.Status.GetErrorText(sc),!'
}
$loaded = Invoke-Iris $commands
for ($i=0; $i -lt $files.Count; $i++) {
    if (-not ($loaded -match ('LOAD_' + $i + '=1'))) { throw "Could not compile $($files[$i])." }
}
$configured = Invoke-Iris @('SET sc=##class(TDA.ImportInstaller).Configure("' + $ProductionName + '") WRITE "CONFIGURE=",$SYSTEM.Status.IsOK(sc)," ",$SYSTEM.Status.GetErrorText(sc),!')
if (-not ($configured -match 'CONFIGURE=1')) { throw 'Production configuration failed.' }
$updated = Invoke-Iris @('SET sc=##class(Ens.Director).UpdateProduction(10,0) WRITE "UPDATE=",$SYSTEM.Status.IsOK(sc)," ",$SYSTEM.Status.GetErrorText(sc),!')
if (-not ($updated -match 'UPDATE=1')) { throw 'Production update failed; inspect the configuration before retrying.' }
$checked = Invoke-Iris @('SET stream=##class(%Stream.TmpCharacter).%New() DO stream.Write("ID"_$CHAR(10)) WRITE "GATEWAY=",##class(TDA.ImportGateway).Execute("unknown.csv",stream),!')
if (-not ($checked -match 'GATEWAY=\{"http_status": 400')) { throw 'Production import health check failed; REST routing has not been enabled.' }
$enabled = Invoke-Iris @('SET ^TDA.Config("ImportViaProduction")=1 WRITE "IMPORT_PRODUCTION_ENABLED=",^TDA.Config("ImportViaProduction"),!')
if (-not ($enabled -match 'IMPORT_PRODUCTION_ENABLED=1')) { throw 'Could not enable production routing.' }
Write-Host 'Import production routing is active.'
