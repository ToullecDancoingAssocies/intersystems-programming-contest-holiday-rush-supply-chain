<# Installe SEEKDATA dans SC en mode de demonstration anonyme explicite. #>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [switch]$AllowAnonymous,
    [string]$ContainerName = 'holiday-rush-iris-serveur',
    [string]$InstanceName = 'IRIS'
)
$ErrorActionPreference = 'Stop'
if (-not $AllowAnonymous) {
    throw 'SEEKDATA permet de lire des globales. Le mode anonyme doit etre explicitement accepte avec -AllowAnonymous.'
}
if (-not $PSCmdlet.ShouldProcess("$ContainerName / $InstanceName / SC", 'installer SEEKDATA en acces anonyme')) { return }
Write-Warning 'SEEKDATA sera accessible anonymement et peut lire des globales du namespace SC. Reservez cette configuration a une instance de demonstration isolee.'
$commands = @(
    'SET sc=$SYSTEM.OBJ.Load("/opt/tda-python/TDA-JwtProbe.cls","ck") WRITE "TDA_LOAD_PROBE=",$SYSTEM.Status.IsOK(sc)," ",$SYSTEM.Status.GetErrorText(sc),!',
    'SET sc=$SYSTEM.OBJ.Load("/opt/tda-python/TDA-SEEKDATA.cls","ck") WRITE "TDA_LOAD_SEEK=",$SYSTEM.Status.IsOK(sc)," ",$SYSTEM.Status.GetErrorText(sc),!',
    'SET sc=$SYSTEM.OBJ.Load("/opt/tda-python/TDA-SetupSeekData.cls","ck") WRITE "TDA_LOAD_SETUP=",$SYSTEM.Status.IsOK(sc)," ",$SYSTEM.Status.GetErrorText(sc),!',
    'HALT'
)
$output = @($commands | & docker exec -i $ContainerName iris session $InstanceName -U SC 2>&1)
$output | ForEach-Object { Write-Host $_ }
if ($LASTEXITCODE -ne 0 -or -not ($output -match 'TDA_LOAD_PROBE=1') -or -not ($output -match 'TDA_LOAD_SEEK=1') -or -not ($output -match 'TDA_LOAD_SETUP=1')) {
    throw 'Chargement ou compilation impossible ; configuration de SEEKDATA non executee.'
}
$output = @('WRITE ##class(TDA.SetupSeekData).Run(),!', 'HALT' | & docker exec -i $ContainerName iris session $InstanceName -U SC 2>&1)
$output | ForEach-Object { Write-Host $_ }
if ($LASTEXITCODE -ne 0 -or -not ($output -match '^TDA_SEEKDATA_SETUP_OK\s*$')) {
    throw 'Configuration de SEEKDATA impossible ; consultez les messages ci-dessus.'
}
Write-Host 'SEEKDATA configure. Verifiez son acces et ses droits.'
