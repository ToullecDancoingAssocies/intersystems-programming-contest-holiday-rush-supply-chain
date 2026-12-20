<# Build and start the local Sam interface. Dependencies live under external/. #>
param([int]$Port = 8095, [string]$Upstream = '')
$ErrorActionPreference = 'Stop'
if (-not $Upstream) {
    $gatewayPort = if ($env:TDA_WEBGATEWAY_PORT) { $env:TDA_WEBGATEWAY_PORT } else { '54774' }
    $Upstream = 'http://127.0.0.1:' + $gatewayPort
}
$root = Split-Path -Parent $PSScriptRoot
$tools = Join-Path $root 'external/tda-front-tools'
$build = Join-Path $root 'external/tda-front-build'
$env:npm_config_cache = Join-Path $root 'external/tda-npm-cache'
$esbuild = Join-Path $tools 'node_modules/.bin/esbuild.cmd'
if (-not (Test-Path $esbuild)) {
    & npm install --prefix $tools --no-save --no-package-lock react@19.2.0 react-dom@19.2.0 esbuild@0.25.12
    if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
}
New-Item -ItemType Directory -Force -Path $build | Out-Null
$env:NODE_PATH = Join-Path $tools 'node_modules'
$bundle = Join-Path $build 'TDA-Sam.js'
& $esbuild (Join-Path $root 'src/TDA-Sam.jsx') --bundle --minify "--outfile=$bundle"
if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' }
Copy-Item -LiteralPath (Join-Path $root 'src/TDA-Sam.html') -Destination (Join-Path $build 'TDA-Sam.html')
Copy-Item -LiteralPath (Join-Path $root 'src/TDA-Sam.css') -Destination (Join-Path $build 'TDA-Sam.css')
& python (Join-Path $root 'src/TDA-FrontendServer.py') --port $Port --upstream $Upstream
if ($LASTEXITCODE -ne 0) { throw "Frontend server stopped with exit code $LASTEXITCODE." }
