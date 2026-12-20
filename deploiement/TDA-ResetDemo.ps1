<# Stop the selected Compose project, archive its durable data, and redeploy. #>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [switch]$AllowAnonymous,
    [string]$ContainerName = 'holiday-rush-iris-serveur',
    [string]$BaseUrl = '',
    [string]$ComposeFile = '',
    [string]$ProjectName = ''
)
$ErrorActionPreference = 'Stop'
if (-not $AllowAnonymous) { throw 'Pass -AllowAnonymous to redeploy the isolated demonstrator with SEEKDATA enabled.' }
$root = Split-Path -Parent $PSScriptRoot
$externalPath = Join-Path $root 'external'
if ((Get-Item -LiteralPath $externalPath -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'The checkout external directory is a junction or symbolic link.' }
$external = (Resolve-Path -LiteralPath $externalPath).Path.TrimEnd('\')
$inspection = @(& docker inspect $ContainerName 2>$null | ConvertFrom-Json)
if ($LASTEXITCODE -ne 0 -or $inspection.Count -ne 1) { throw 'Could not inspect the selected container.' }
$mounts = @($inspection[0].Mounts | Where-Object { $_.Destination -eq '/external' })
if ($mounts.Count -ne 1) { throw 'Could not identify the selected container durable mount.' }
$mount = (Resolve-Path -LiteralPath $mounts[0].Source).Path
$source = (Resolve-Path -LiteralPath (Join-Path $mount 'dur')).Path.TrimEnd('\')
if (-not $source.StartsWith($external + '\', [StringComparison]::OrdinalIgnoreCase) -or [IO.Path]::GetFileName($source) -ne 'dur') {
    throw 'The resolved durable directory is outside this checkout external directory.'
}
$part = $external
foreach ($component in $source.Substring($external.Length).TrimStart('\').Split('\')) {
    $part = Join-Path $part $component
    if ((Get-Item -LiteralPath $part -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'The durable path contains a junction or symbolic link.' }
}
$expectedProject = if ($ProjectName) { $ProjectName } else { 'holiday-rush-contest' }
$actualProject = [string]$inspection[0].Config.Labels.'com.docker.compose.project'
if ($actualProject -ne $expectedProject) { throw 'The container does not belong to the selected Compose project.' }
$archive = Join-Path (Split-Path -Parent $source) ('TDA-before-reset-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '-' + [guid]::NewGuid().ToString('N').Substring(0,8))
if ((Test-Path -LiteralPath $archive) -or -not ([IO.Path]::GetFullPath($archive)).StartsWith($external + '\', [StringComparison]::OrdinalIgnoreCase)) { throw 'Invalid archive destination.' }
if (-not $PSCmdlet.ShouldProcess($source, "stop project $expectedProject and move its durable state to $archive")) { return }
$composeArgs = @('-p', $expectedProject)
if ($ComposeFile) { $composeArgs += @('-f', $ComposeFile) }
else { $composeArgs += @('-f', (Join-Path $root 'docker-compose.yml'), '-f', (Join-Path $root 'TDA-cpf.compose.yml'), '-f', (Join-Path $root 'TDA-seq.compose.yml')) }
& docker compose @composeArgs --profile sim stop --timeout 90
if ($LASTEXITCODE -ne 0) { throw 'Could not stop the selected project; durable data was not moved.' }
Move-Item -LiteralPath $source -Destination $archive
Write-Host "Previous durable state retained at $archive"
if ($ComposeFile -and [IO.Path]::GetFileName($ComposeFile) -eq 'TDA-IsolatedScenario.compose.yml') { $env:TDA_CPF_MERGE_FILE = '/opt/tda-isolated-merge.cpf' }
& (Join-Path $PSScriptRoot 'TDA-Deploy.ps1') -AllowAnonymous -ContainerName $ContainerName -BaseUrl $BaseUrl -ComposeFile $ComposeFile -ProjectName $ProjectName -RecreateServices
