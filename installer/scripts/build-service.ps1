<#
.SYNOPSIS
    Builds the service host into a self-contained folder with PyInstaller.

.DESCRIPTION
    Produces installer/output/PingMonitorService/PingMonitorService.exe plus its dependencies.
    The folder is what the installer copies to Program Files and what WinSW runs as the service.
    Needs no administrator rights.

.EXAMPLE
    pwsh -File installer/scripts/build-service.ps1
#>
[CmdletBinding()]
param(
    [string]$Python = (Join-Path $PSScriptRoot '..\..\backend\.venv\Scripts\python.exe'),
    [string]$OutputRoot = (Join-Path $PSScriptRoot '..\output'),
    [string]$WorkRoot = (Join-Path $PSScriptRoot '..\tmp')
)

$ErrorActionPreference = 'Stop'

if (-not (Test-Path -LiteralPath $Python)) {
    throw "Python not found at '$Python'. Create the backend virtual environment first (see README.md)."
}

$backend = (Resolve-Path (Join-Path $PSScriptRoot '..\..\backend')).Path
$dist = [IO.Path]::GetFullPath($OutputRoot)
$work = [IO.Path]::GetFullPath($WorkRoot)

Write-Host "Building PingMonitorService from $backend"

# PyInstaller writes its progress to stderr, which the error preference would otherwise turn into a
# terminating error, so the call runs with errors flowing into the console and the exit code is
# checked explicitly.
$ErrorActionPreference = 'Continue'

& $Python -m PyInstaller `
    --noconfirm `
    --clean `
    --onedir `
    --name PingMonitorService `
    --distpath $dist `
    --workpath $work `
    --specpath $work `
    --paths $backend `
    --exclude-module tkinter `
    --exclude-module unittest `
    --exclude-module pydoc `
    (Join-Path $backend 'app\service.py') 2>&1 | ForEach-Object { Write-Host $_ }

$pyInstallerExit = $LASTEXITCODE
$ErrorActionPreference = 'Stop'

if ($pyInstallerExit -ne 0) {
    throw "PyInstaller failed with exit code $pyInstallerExit"
}

$exe = Join-Path $dist 'PingMonitorService\PingMonitorService.exe'
if (-not (Test-Path -LiteralPath $exe)) {
    throw "Expected the build to produce '$exe'"
}

Write-Host "Built $exe"
Write-Host ("Size: {0:N1} MB" -f ((Get-ChildItem (Split-Path $exe) -Recurse -File | Measure-Object Length -Sum).Sum / 1MB))
