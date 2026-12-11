<#
.SYNOPSIS
    Stops and removes the PingMonitor service.

.DESCRIPTION
    Unregisters the service and, unless -KeepFiles is given, removes the installed files from
    Program Files. Must run as an administrator.

.EXAMPLE
    pwsh -File installer/scripts/uninstall-service.ps1
    pwsh -File installer/scripts/uninstall-service.ps1 -KeepFiles
#>
#Requires -RunAsAdministrator
[CmdletBinding()]
param(
    [string]$InstallRoot = (Join-Path $env:ProgramFiles 'PingMonitor'),
    [switch]$KeepFiles
)

$ErrorActionPreference = 'Stop'

$serviceExe = Join-Path $InstallRoot 'PingMonitor.exe'

if (-not (Test-Path -LiteralPath $serviceExe)) {
    Write-Host "No installation found at $InstallRoot"
    return
}

if (Get-Service -Name 'PingMonitor' -ErrorAction SilentlyContinue) {
    Write-Host 'Stopping the service'
    Stop-Service -Name 'PingMonitor' -Force
    Start-Sleep -Seconds 2

    Write-Host 'Unregistering the service'
    & $serviceExe uninstall
    if ($LASTEXITCODE -ne 0) { throw "WinSW uninstall failed with exit code $LASTEXITCODE" }
}

if (-not $KeepFiles) {
    Write-Host "Removing $InstallRoot"
    Remove-Item -LiteralPath $InstallRoot -Recurse -Force
}

# Logs and any future database stay in ProgramData on purpose; removing them is the owner's call.
$dataRoot = Join-Path $env:ProgramData 'PingMonitor'
if (Test-Path -LiteralPath $dataRoot) {
    Write-Host "Logs and data kept in $dataRoot"
}

Write-Host 'Uninstalled.'
