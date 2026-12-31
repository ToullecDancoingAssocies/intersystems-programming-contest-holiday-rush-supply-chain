<# Deploy the local contest demonstrator. Run from any working directory. #>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [switch]$AllowAnonymous,
    [ValidateRange(1, 1800)][int]$WaitTimeoutSeconds = 300,
    [string]$ContainerName = 'holiday-rush-iris-serveur',
    [string]$BaseUrl = '',
    [string]$ComposeFile = '',
    [string]$ProjectName = '',
    [switch]$RecreateServices
)
$ErrorActionPreference = 'Stop'
# macOS/Linux: fall back to python3 when no 'python' command exists.
if (-not (Get-Command python -ErrorAction SilentlyContinue) -and (Get-Command python3 -ErrorAction SilentlyContinue)) {
    function python { & python3 @args }
}
if (-not $BaseUrl) {
    $gatewayPort = if ($env:TDA_WEBGATEWAY_PORT) { $env:TDA_WEBGATEWAY_PORT } else { '54774' }
    $BaseUrl = 'http://127.0.0.1:' + $gatewayPort + '/api/compass/v1'
}
if (-not $AllowAnonymous) {
    throw 'SEEKDATA permits anonymous access to SC globals. Pass -AllowAnonymous to deploy the isolated contest demonstrator.'
}
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Docker CLI not found; start Docker Desktop and install Docker Compose.' }
if (-not (Get-Command python -ErrorAction SilentlyContinue)) { throw 'Python not found in PATH.' }

$root = Split-Path -Parent $PSScriptRoot
$composeArgs = @()
if ($ProjectName) { $composeArgs += @('-p', $ProjectName) }
if ($ComposeFile) { $composeArgs += @('-f', $ComposeFile) }
else { $composeArgs += @('-f', (Join-Path $root 'docker-compose.yml'), '-f', (Join-Path $root 'TDA-cpf.compose.yml'), '-f', (Join-Path $root 'TDA-seq.compose.yml')) }
if ($WhatIfPreference) {
    Write-Host 'Plan: stage CPF; start IRIS, Gateway and simulators; configure JWT, demo account and production; create structures; import and verify CSV data; prepare fictional references; load and test synthetic history.'
    return
}
if (-not $PSCmdlet.ShouldProcess('Local Docker / IRIS SC', 'deploy the contest demonstrator')) { return }

Write-Host '[1/11] Stage CPF merge file'
& (Join-Path $PSScriptRoot 'TDA-StageCpf.ps1')
Write-Host '[2/11] Start and wait for IRIS, Gateway and simulated actors'
if (-not $ComposeFile) {
    & docker volume create intersystems-programming-contest-holiday-rush-supply-chain_seq-data | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Could not create or inspect the Seq volume.' }
}
$upArgs = @('up', '-d', '--wait', '--wait-timeout', "$WaitTimeoutSeconds")
if ($RecreateServices) { $upArgs += '--force-recreate' }
& docker compose @composeArgs --profile sim @upArgs sco webgateway sim-supplier sim-carrier seq
if ($LASTEXITCODE -ne 0) { throw 'Docker Compose failed or services did not become ready.' }
& python (Join-Path $PSScriptRoot 'TDA-WaitIris.py') $ContainerName --timeout $WaitTimeoutSeconds
if ($LASTEXITCODE -ne 0) { throw 'IRIS CPF initialization did not complete.' }
Write-Host '[3/11] Check SC namespace'
$check = @('WRITE "TDA_NAMESPACE=",$NAMESPACE,!', 'HALT' | & docker exec -i $ContainerName iris session IRIS -U SC 2>&1)
$check | ForEach-Object { Write-Host $_ }
if ($LASTEXITCODE -ne 0 -or -not ($check -match '^TDA_NAMESPACE=SC\s*$')) { throw 'Could not open namespace SC.' }
Write-Host '[4/11] Configure JWT and the demo account'
& (Join-Path $PSScriptRoot 'TDA-SetupJwt.ps1') -ContainerName $ContainerName
& (Join-Path $PSScriptRoot 'TDA-SetupDemoUser.ps1') -ContainerName $ContainerName
Write-Host '[5/11] Configure anonymous SEEKDATA'
& (Join-Path $PSScriptRoot 'TDA-SetupSeekData.ps1') -AllowAnonymous -ContainerName $ContainerName
Write-Host '[6/11] Create and check extension models'
$env:TDA_IRIS_CONTAINER = $ContainerName
$env:TDA_TEST_BASE_URL = $BaseUrl
& python (Join-Path $root 'tests/TDA-TestCreateModels.py')
if ($LASTEXITCODE -ne 0) { throw 'Model creation or verification failed.' }
& python (Join-Path $root 'tests/TDA-TestWarehouseSettingsSetup.py')
if ($LASTEXITCODE -ne 0) { throw 'Warehouse settings initialization failed.' }
Write-Host '[7/11] Activate IRIS import production'
& (Join-Path $PSScriptRoot 'TDA-ConfigureImportProduction.ps1') -ContainerName $ContainerName
Write-Host '[8/11] Load reference data and remaining contest CSVs'
& python (Join-Path $root 'tests/TDA-TestReferenceData.py')
if ($LASTEXITCODE -ne 0) { throw 'Reference data loading failed.' }
& python (Join-Path $root 'tests/TDA-ImportRemainingData.py')
if ($LASTEXITCODE -ne 0) { throw 'Contest data import or SQL verification failed.' }
Write-Host '[9/11] Prepare fictional stock, supplier and sales references'
& (Join-Path $PSScriptRoot 'TDA-PrepareDemoData.ps1') -ContainerName $ContainerName
Write-Host '[10/11] Load synthetic history'
& python (Join-Path $root 'tests/TDA-TestHistoryData.py')
if ($LASTEXITCODE -ne 0) { throw 'Synthetic history loading or verification failed.' }
Write-Host '[11/11] Test six history REST requests'
& python (Join-Path $root 'tests/TDA-TestHistoryRest.py')
if ($LASTEXITCODE -ne 0) { throw 'History REST verification failed.' }
Write-Host 'Deployment completed. Start the interface with deploiement/TDA-StartFrontend.ps1 and use the TDA demo account.'
