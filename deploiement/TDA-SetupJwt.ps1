<#
.SYNOPSIS
Installe la classe de test REST et configure JWT dans l'instance IRIS du projet.
.EXAMPLE
.\deploiement\TDA-SetupJwt.ps1 -WhatIf
.EXAMPLE
.\deploiement\TDA-SetupJwt.ps1
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [string]$ContainerName = 'holiday-rush-iris-serveur',
    [string]$InstanceName = 'IRIS'
)

$ErrorActionPreference = 'Stop'
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw 'La commande Docker est introuvable.'
}
foreach ($source in @('TDA-JwtProbe.cls', 'TDA-SetupJwt.cls')) {
    if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot "..\src\$source") -PathType Leaf)) {
        throw "Source introuvable : $source"
    }
}
$running = [string](& docker inspect --format '{{.State.Running}}' $ContainerName 2>$null)
if ($LASTEXITCODE -ne 0 -or $running.Trim() -ne 'true') {
    throw "Le conteneur '$ContainerName' doit etre demarre. Utilisez : docker compose up -d sco webgateway"
}

if (-not $PSCmdlet.ShouldProcess("$ContainerName / $InstanceName / SC", 'installer les classes et configurer le JWT IRIS')) {
    return
}

# Les fichiers viennent du montage ./src:/opt/tda-python defini par Compose.
$loadCommands = @(
    'SET sc=$SYSTEM.OBJ.Load("/opt/tda-python/TDA-JwtProbe.cls","ck") WRITE "TDA_LOAD_PROBE=",$SYSTEM.Status.IsOK(sc)," ",$SYSTEM.Status.GetErrorText(sc),!',
    'SET sc=$SYSTEM.OBJ.Load("/opt/tda-python/TDA-SetupJwt.cls","ck") WRITE "TDA_LOAD_SETUP=",$SYSTEM.Status.IsOK(sc)," ",$SYSTEM.Status.GetErrorText(sc),!',
    'HALT'
)
$loaded = $false
for ($attempt = 1; $attempt -le 5; $attempt++) {
    $loadOutput = @($loadCommands | & docker exec -i $ContainerName iris session $InstanceName -U SC 2>&1)
    $loadOutput | ForEach-Object { Write-Host $_ }
    if ($LASTEXITCODE -eq 0 -and ($loadOutput -match 'TDA_LOAD_PROBE=1') -and ($loadOutput -match 'TDA_LOAD_SETUP=1')) { $loaded = $true; break }
    if ($attempt -lt 5) { Write-Host 'IRIS is still initializing; retrying class compilation.'; Start-Sleep -Seconds 2 }
}
if (-not $loaded) {
    throw 'Echec du chargement ou de la compilation des classes ; configuration JWT non executee.'
}

$setupOutput = @('WRITE ##class(TDA.SetupJwt).Run(),!', 'HALT' | & docker exec -i $ContainerName iris session $InstanceName -U SC 2>&1)
$setupOutput | ForEach-Object { Write-Host $_ }
if ($LASTEXITCODE -ne 0 -or -not ($setupOutput -match 'TDA_SETUP_OK')) {
    throw 'La configuration JWT a echoue ; consultez les messages ci-dessus.'
}
Write-Host 'Configuration terminee. Verifiez ensuite la connexion et le renouvellement des jetons.'
