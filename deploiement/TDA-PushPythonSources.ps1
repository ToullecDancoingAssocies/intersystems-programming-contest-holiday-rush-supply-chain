<#
.SYNOPSIS
Copie les sources Python du projet dans MGR/PYTHON du conteneur IRIS/SCO actif.

.EXAMPLE
.\deploiement\TDA-PushPythonSources.ps1

.EXAMPLE
.\deploiement\TDA-PushPythonSources.ps1 -WhatIf

.NOTES
Le script agit sur un conteneur en cours d'execution, pas sur une image Docker
immuable. Les modifications sont donc a refaire apres une recreation du conteneur,
ou a integrer au Dockerfile lorsqu'elles doivent faire partie de l'image.
#>
[CmdletBinding(SupportsShouldProcess = $true, ConfirmImpact = 'Medium')]
param(
    [Parameter()]
    [string]$ContainerName = 'holiday-rush-iris-serveur',

    [Parameter()]
    [string]$SourceDirectory = (Join-Path $PSScriptRoot '..\src'),

    [Parameter()]
    [string]$TargetDirectory = '/usr/irissys/mgr/PYTHON'
)

$ErrorActionPreference = 'Stop'

function Invoke-Docker {
    param([Parameter(Mandatory)][string[]]$Arguments)

    & docker @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "La commande Docker a echoue : docker $($Arguments -join ' ')"
    }
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw 'Docker CLI est introuvable. Demarrez Docker Desktop puis relancez le script.'
}

$resolvedSource = (Resolve-Path -LiteralPath $SourceDirectory).Path
$pythonFiles = @(Get-ChildItem -LiteralPath $resolvedSource -Filter '*.py' -File | Sort-Object Name)
if ($pythonFiles.Count -eq 0) {
    throw "Aucun fichier *.py trouve dans '$resolvedSource'."
}

$running = [string](& docker inspect --format '{{.State.Running}}' $ContainerName 2>$null)
if ($LASTEXITCODE -ne 0 -or $running.Trim() -ne 'true') {
    throw "Le conteneur '$ContainerName' est introuvable ou n'est pas demarre. Lancez 'docker compose up -d sco'."
}

# Cree le repertoire si l'image SCO ne l'a pas encore initialise.
if ($PSCmdlet.ShouldProcess("$ContainerName`:$TargetDirectory", 'creer le repertoire Python cible')) {
    Invoke-Docker @('exec', $ContainerName, 'mkdir', '-p', $TargetDirectory)
}

foreach ($pythonFile in $pythonFiles) {
    $destination = "$ContainerName`:$TargetDirectory/"
    if ($PSCmdlet.ShouldProcess($destination, "copier $($pythonFile.Name)")) {
        Invoke-Docker @('cp', $pythonFile.FullName, $destination)
    }
}

if (-not $WhatIfPreference) {
    $deployed = (& docker exec $ContainerName bash -lc "find '$TargetDirectory' -maxdepth 1 -type f -name '*.py' -printf '%f\n' | sort")
    if ($LASTEXITCODE -ne 0) {
        throw "Impossible de verifier les fichiers dans '$TargetDirectory'."
    }

    $missing = @($pythonFiles.Name | Where-Object { $_ -notin $deployed })
    if ($missing.Count -gt 0) {
        throw "Verification incomplete : $($missing -join ', ')"
    }

    Write-Host "Deployment termine : $($pythonFiles.Count) fichier(s) Python dans $ContainerName`:$TargetDirectory"
}
