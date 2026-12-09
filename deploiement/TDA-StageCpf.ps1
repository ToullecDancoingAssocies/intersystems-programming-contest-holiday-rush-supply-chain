<# Prepare le fichier de fusion CPF sur le montage externe sans ecraser un fichier existant. #>
[CmdletBinding(SupportsShouldProcess = $true)]
param()
$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot 'TDA-iris-merge.cpf'
$targetDir = Join-Path (Split-Path -Parent $PSScriptRoot) 'external/tda-config'
$target = Join-Path $targetDir 'TDA-iris-merge.cpf'
if (-not (Test-Path -LiteralPath $source -PathType Leaf)) { throw "Fichier source introuvable : $source" }
if (Test-Path -LiteralPath $target) {
    if ((Get-FileHash -LiteralPath $source).Hash -eq (Get-FileHash -LiteralPath $target).Hash) {
        Write-Host "Fichier deja prepare : $target"
        return
    }
    throw "Un fichier different existe deja : $target. Comparez les fichiers avant toute mise a jour manuelle."
}
if ($PSCmdlet.ShouldProcess($target, 'preparer le fichier de fusion CPF')) {
    New-Item -ItemType Directory -Force -Path $targetDir | Out-Null
    Copy-Item -LiteralPath $source -Destination $target
    Write-Host "Fichier prepare : $target"
}
