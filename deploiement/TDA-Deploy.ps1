<# Deploy the local contest demonstrator. Run from any working directory. #>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [switch]$AllowAnonymous,
    [ValidateRange(1, 1800)][int]$WaitTimeoutSeconds = 300
)
$ErrorActionPreference = 'Stop'
if (-not $AllowAnonymous) {
    throw 'SEEKDATA permits anonymous access to SC globals. Pass -AllowAnonymous to deploy the isolated contest demonstrator.'
}
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Docker CLI not found; start Docker Desktop and install Docker Compose.' }
if (-not (Get-Command python -ErrorAction SilentlyContinue)) { throw 'Python not found in PATH.' }

$root = Split-Path -Parent $PSScriptRoot
$composeFile = Join-Path $root 'docker-compose.yml'
$overrideFile = Join-Path $root 'TDA-cpf.compose.yml'
if ($WhatIfPreference) {
    Write-Host 'Plan: stage CPF; start and wait for Compose services; check SC; configure JWT and anonymous SEEKDATA; create model structures; load reference data; load and test synthetic history.'
    return
}
if (-not $PSCmdlet.ShouldProcess('Local Docker / IRIS SC', 'deploy the contest demonstrator')) { return }

Write-Host '[1/9] Stage CPF merge file'
& (Join-Path $PSScriptRoot 'TDA-StageCpf.ps1')
Write-Host '[2/9] Start and wait for IRIS and Web Gateway'
& docker compose -f $composeFile -f $overrideFile up -d --wait --wait-timeout $WaitTimeoutSeconds sco webgateway
if ($LASTEXITCODE -ne 0) { throw 'Docker Compose failed or services did not become ready.' }
Write-Host '[3/9] Check SC namespace'
$check = @('WRITE "TDA_NAMESPACE=",$NAMESPACE,!', 'HALT' | & docker exec -i holiday-rush-iris-serveur iris session IRIS -U SC 2>&1)
$check | ForEach-Object { Write-Host $_ }
if ($LASTEXITCODE -ne 0 -or -not ($check -match '^TDA_NAMESPACE=SC\s*$')) { throw 'Could not open namespace SC.' }
Write-Host '[4/9] Configure JWT'
& (Join-Path $PSScriptRoot 'TDA-SetupJwt.ps1')
Write-Host '[5/9] Configure anonymous SEEKDATA'
& (Join-Path $PSScriptRoot 'TDA-SetupSeekData.ps1') -AllowAnonymous
Write-Host '[6/9] Create and check extension models'
& python (Join-Path $root 'tests/TDA-TestCreateModels.py')
if ($LASTEXITCODE -ne 0) { throw 'Model creation or verification failed.' }
& python (Join-Path $root 'tests/TDA-TestWarehouseSettingsSetup.py')
if ($LASTEXITCODE -ne 0) { throw 'Warehouse settings initialization failed.' }
Write-Host '[7/9] Load reference data'
& python (Join-Path $root 'tests/TDA-TestReferenceData.py')
if ($LASTEXITCODE -ne 0) { throw 'Reference data loading failed.' }
Write-Host '[8/9] Load synthetic history'
& python (Join-Path $root 'tests/TDA-TestHistoryData.py')
if ($LASTEXITCODE -ne 0) { throw 'Synthetic history loading or verification failed.' }
Write-Host '[9/9] Test six history REST requests'
& python (Join-Path $root 'tests/TDA-TestHistoryRest.py')
if ($LASTEXITCODE -ne 0) { throw 'History REST verification failed.' }
Write-Host 'Deployment steps completed. The TDA account and permissions must exist; validate JWT and the application on this instance.'
