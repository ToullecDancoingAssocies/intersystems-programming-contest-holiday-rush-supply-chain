<# Prepare authorized fictional stock, supplier data, environmental limits and sale prices. #>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [ValidatePattern('^\d{4}-\d{2}-\d{2}$')][string]$AsOf = (Get-Date -Format 'yyyy-MM-dd'),
    [string]$ContainerName = 'holiday-rush-iris-serveur',
    [string]$InstanceName = 'IRIS'
)
$ErrorActionPreference = 'Stop'
$parsed = [datetime]::MinValue
if (-not [datetime]::TryParseExact($AsOf, 'yyyy-MM-dd', [Globalization.CultureInfo]::InvariantCulture, [Globalization.DateTimeStyles]::None, [ref]$parsed)) { throw 'AsOf must be a valid ISO date.' }
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Docker is required.' }
if (-not $PSCmdlet.ShouldProcess("$ContainerName / SC", 'prepare fictional demonstrator stock and references')) { return }
$classes = @('TDA-StockSetup.cls','TDA-DemoCommercialSetup.cls','TDA-ConvertInitialAssortments.cls','TDA-DefaultEnvironment.cls','TDA-DemoSalePrices.cls')
$commands = @()
for ($i=0; $i -lt $classes.Count; $i++) {
    $commands += 'SET sc=$SYSTEM.OBJ.Load("/opt/tda-python/' + $classes[$i] + '","ck") WRITE "LOAD_' + $i + '=",$SYSTEM.Status.IsOK(sc)," ",$SYSTEM.Status.GetErrorText(sc),!'
}
$loaded = @($commands + 'HALT' | & docker exec -i $ContainerName iris session $InstanceName -U SC 2>&1)
$loaded | ForEach-Object { Write-Host $_ }
if ($LASTEXITCODE -ne 0) { throw 'IRIS class loading failed.' }
for ($i=0; $i -lt $classes.Count; $i++) {
    if (-not ($loaded -match ('LOAD_' + $i + '=1'))) { throw "Could not compile $($classes[$i])." }
}
$steps = @(
    @{ Name='STOCK'; Call='##class(TDA.StockSetup).Apply("' + $AsOf + '")' },
    @{ Name='SUPPLIERS'; Call='##class(TDA.DemoCommercialSetup).Apply()' },
    @{ Name='ASSORTMENTS'; Call='##class(TDA.ConvertInitialAssortments).Apply()' },
    @{ Name='ENVIRONMENT'; Call='##class(TDA.DefaultEnvironment).Apply()' },
    @{ Name='SALE_PRICES'; Call='##class(TDA.DemoSalePrices).Apply()' }
)
foreach ($step in $steps) {
    $command = 'TRY { SET result=' + $step.Call + ' WRITE "STEP_' + $step.Name + '=",result,! } CATCH ex { WRITE "STEP_ERROR_' + $step.Name + '=",ex.DisplayString(),! }'
    $output = @($command, 'HALT' | & docker exec -i $ContainerName iris session $InstanceName -U SC 2>&1)
    $output | ForEach-Object { Write-Host $_ }
    if ($LASTEXITCODE -ne 0 -or -not ($output -match ('STEP_' + $step.Name + '=')) -or ($output -match ('STEP_ERROR_' + $step.Name + '='))) { throw "Demo preparation step $($step.Name) failed." }
}
Write-Host 'Fictional demo references and initial stock prepared; see the printed backup paths.'
