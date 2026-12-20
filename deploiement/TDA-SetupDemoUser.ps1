<# Create the explicitly authorized TDA/TDA demo account if it is absent. #>
param([string]$ContainerName = 'holiday-rush-iris-serveur', [string]$InstanceName = 'IRIS')
$ErrorActionPreference = 'Stop'
$commands = @(
    'IF ##class(Security.Users).Exists("TDA") { WRITE "TDA_DEMO_EXISTS",! } ELSE { SET sc=##class(Security.Users).Create("TDA","%All","TDA","Demo user","SC","","",0,1,"Holiday Rush demonstration") IF $SYSTEM.Status.IsOK(sc) { WRITE "TDA_DEMO_CREATED",! } ELSE { WRITE "TDA_DEMO_ERROR=",$SYSTEM.Status.GetErrorText(sc),! } }',
    'HALT'
)
$output = @($commands | & docker exec -i $ContainerName iris session $InstanceName -U %SYS 2>&1)
$output | ForEach-Object { Write-Host $_ }
if ($LASTEXITCODE -ne 0 -or ($output -match 'TDA_DEMO_ERROR=') -or -not ($output -match 'TDA_DEMO_(EXISTS|CREATED)')) {
    throw 'Unable to verify or create the TDA demo account.'
}
Write-Host 'An existing TDA account was not modified; subsequent REST checks validate its password and permissions.'
