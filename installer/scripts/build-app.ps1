<#
.SYNOPSIS
    Builds the whole application into one distributable folder.

.DESCRIPTION
    Builds the web UI with Vite, then packages the backend with PyInstaller and copies the built UI
    inside it, so the executable serves the dashboard itself. The result is what the installer puts
    in Program Files.

    Needs no administrator rights.

.EXAMPLE
    pwsh -File installer/scripts/build-app.ps1
#>
[CmdletBinding()]
param(
    [string]$Python = '',
    [string]$OutputRoot = '',
    [string]$WorkRoot = ''
)

$ErrorActionPreference = 'Stop'

# $PSScriptRoot is empty while parameter defaults are bound in Windows PowerShell 5.1, so the paths
# are filled in here instead of in the param block.
if (-not $Python) {
    $Python = Join-Path $PSScriptRoot '..\..\backend\.venv\Scripts\python.exe'
}
if (-not $OutputRoot) { $OutputRoot = Join-Path $PSScriptRoot '..\output' }
if (-not $WorkRoot) { $WorkRoot = Join-Path $PSScriptRoot '..\tmp' }

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$backend = Join-Path $repoRoot 'backend'
$frontend = Join-Path $repoRoot 'frontend'
$dist = [IO.Path]::GetFullPath($OutputRoot)
$work = [IO.Path]::GetFullPath($WorkRoot)

if (-not (Test-Path -LiteralPath $Python)) {
    throw "Python not found at '$Python'. Create the backend virtual environment first (see README.md)."
}

Write-Host 'Building the web UI'
# npm writes its progress to stderr, which the error preference would otherwise turn into a
# terminating error, so the call runs with errors flowing and the exit code is checked explicitly.
$ErrorActionPreference = 'Continue'
& npm.cmd --prefix $frontend run build 2>&1 | ForEach-Object { Write-Host $_ }
$npmExit = $LASTEXITCODE
$ErrorActionPreference = 'Stop'

if ($npmExit -ne 0) {
    throw "The web UI build failed with exit code $npmExit"
}



$uiDist = Join-Path $frontend 'dist'
if (-not (Test-Path -LiteralPath (Join-Path $uiDist 'index.html'))) {
    throw "The web UI build produced no index.html in $uiDist"
}

Write-Host 'Refreshing the IEEE OUI registry'
# The build script keeps the checked-in bundle if IEEE is unreachable, so an offline build still works.
Push-Location $backend
$ErrorActionPreference = 'Continue'
& $Python -m scripts.build_oui_data 2>&1 | ForEach-Object { Write-Host $_ }
$ouiExit = $LASTEXITCODE
Pop-Location
$ErrorActionPreference = 'Stop'
if ($ouiExit -ne 0) {
    throw "The OUI data build failed with exit code $ouiExit"
}

Write-Host 'Packaging the application'
$ErrorActionPreference = 'Continue'

& $Python -m PyInstaller `
    --noconfirm `
    --clean `
    --onedir `
    --name PulseMonitor `
    --distpath $dist `
    --workpath $work `
    --specpath $work `
    --paths $backend `
    --add-data "$uiDist;static" `
    --add-data "$backend\migrations;migrations" `
    --add-data "$backend\app\data;data" `
    --exclude-module tkinter `
    --exclude-module mypy `
    --exclude-module pytest `
    --exclude-module _pytest `
    --exclude-module unittest `
    --exclude-module pydoc `
    (Join-Path $backend 'app\service.py') 2>&1 | ForEach-Object { Write-Host $_ }

$pyInstallerExit = $LASTEXITCODE
$ErrorActionPreference = 'Stop'

if ($pyInstallerExit -ne 0) {
    throw "PyInstaller failed with exit code $pyInstallerExit"
}

$exe = Join-Path $dist 'PulseMonitor\PulseMonitor.exe'
if (-not (Test-Path -LiteralPath $exe)) {
    throw "Expected the build to produce '$exe'"
}

$size = (Get-ChildItem (Split-Path $exe) -Recurse -File | Measure-Object Length -Sum).Sum / 1MB
Write-Host ("Built {0} ({1:N1} MB)" -f $exe, $size)
Write-Host 'The installer copies this folder to Program Files and runs PulseMonitor.exe as the service.'
