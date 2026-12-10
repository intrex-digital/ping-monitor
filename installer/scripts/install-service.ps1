<#
.SYNOPSIS
    Installs PingMonitorService as an automatic Windows service running as LocalService.

.DESCRIPTION
    Copies the built service and the WinSW wrapper into Program Files, writes the service
    configuration, registers the service, sets it to restart on failure and starts it.

    Must run as an administrator. Build the payload first with build-service.ps1.

.EXAMPLE
    pwsh -File installer/scripts/install-service.ps1 -Targets 192.168.1.1,8.8.8.8
#>
#Requires -RunAsAdministrator
[CmdletBinding()]
param(
    [string]$InstallRoot = (Join-Path $env:ProgramFiles 'PingMonitor'),
    [string[]]$Targets = @('127.0.0.1'),
    [int]$IntervalSeconds = 5
)

$ErrorActionPreference = 'Stop'

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$payload = Join-Path $repoRoot 'installer\output\PingMonitorService'
$winsw = Join-Path $repoRoot 'installer\services\bin\WinSW-x64.exe'
$template = Join-Path $repoRoot 'installer\services\PingMonitor.xml'

if (-not (Test-Path -LiteralPath (Join-Path $payload 'PingMonitorService.exe'))) {
    throw "The service payload is missing. Run installer/scripts/build-service.ps1 first."
}

if (-not (Test-Path -LiteralPath $winsw)) {
    Write-Host 'WinSW is missing; downloading it.'
    & (Join-Path $PSScriptRoot 'get-winsw.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'Could not obtain WinSW.' }
}

if (Get-Service -Name 'PingMonitor' -ErrorAction SilentlyContinue) {
    throw "A service named PingMonitor already exists. Run uninstall-service.ps1 first."
}

Write-Host "Installing to $InstallRoot"
New-Item -ItemType Directory -Path $InstallRoot -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $InstallRoot 'logs') -Force | Out-Null

Copy-Item -LiteralPath $payload -Destination $InstallRoot -Recurse -Force
Copy-Item -LiteralPath $winsw -Destination (Join-Path $InstallRoot 'PingMonitor.exe') -Force

# WinSW reads PingMonitor.xml from the folder holding PingMonitor.exe.
$config = Get-Content -LiteralPath $template -Raw
$config = $config.Replace('{{TARGETS}}', ($Targets -join ','))
$config = $config.Replace('{{INTERVAL}}', $IntervalSeconds.ToString())
$configPath = Join-Path $InstallRoot 'PingMonitor.xml'
Set-Content -LiteralPath $configPath -Value $config -Encoding UTF8

$serviceExe = Join-Path $InstallRoot 'PingMonitor.exe'

Write-Host 'Registering the service'
& $serviceExe install
if ($LASTEXITCODE -ne 0) { throw "WinSW install failed with exit code $LASTEXITCODE" }

# Restarting on failure is part of the service contract in ARCHITECTURE.md.
& sc.exe failure PingMonitor reset= 86400 actions= restart/10000/restart/30000// | Out-Null

Write-Host 'Starting the service'
& $serviceExe start
if ($LASTEXITCODE -ne 0) { throw "WinSW start failed with exit code $LASTEXITCODE" }

Get-Service -Name 'PingMonitor' | Select-Object Name, Status, StartType | Format-Table -AutoSize

Write-Host "Installed. Logs are in $(Join-Path $InstallRoot 'logs')."
Write-Host 'Reboot, then check the log to confirm it survives with nobody signed in.'
