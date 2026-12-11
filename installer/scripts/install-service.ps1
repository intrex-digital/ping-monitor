<#
.SYNOPSIS
    Installs PingMonitorService as an automatic Windows service running as LocalService.

.DESCRIPTION
    Copies the built service and the WinSW wrapper into Program Files, writes the service
    configuration, registers the service, forces the account and start type to the values
    ARCHITECTURE.md requires, checks them, and starts the service.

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

$serviceName = 'PingMonitor'
$serviceAccount = 'NT AUTHORITY\LocalService'

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$payload = Join-Path $repoRoot 'installer\output\PingMonitorService'
$winsw = Join-Path $repoRoot 'installer\services\bin\WinSW-x64.exe'
$template = Join-Path $repoRoot 'installer\services\PingMonitor.xml'

if (-not (Test-Path -LiteralPath (Join-Path $payload 'PingMonitorService.exe'))) {
    throw 'The service payload is missing. Run installer/scripts/build-service.ps1 first.'
}

if (-not (Test-Path -LiteralPath $winsw)) {
    Write-Host 'WinSW is missing; downloading it.'
    & (Join-Path $PSScriptRoot 'get-winsw.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'Could not obtain WinSW.' }
}

if (Get-Service -Name $serviceName -ErrorAction SilentlyContinue) {
    throw "A service named $serviceName already exists. Run uninstall-service.ps1 first."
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
Set-Content -LiteralPath (Join-Path $InstallRoot 'PingMonitor.xml') -Value $config -Encoding UTF8

$serviceExe = Join-Path $InstallRoot 'PingMonitor.exe'

Write-Host 'Registering the service'
& $serviceExe install
if ($LASTEXITCODE -ne 0) { throw "WinSW install failed with exit code $LASTEXITCODE" }

# The account and the start type are set here rather than trusted to the wrapper's XML: the WinSW
# build this project ships installed LocalSystem with a delayed start even when the XML asked
# otherwise. Both are then read back, so a wrong install fails loudly instead of silently.
Write-Host "Setting the service account to $serviceAccount"
& sc.exe config $serviceName obj= $serviceAccount password= '' | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Could not set the service account (exit code $LASTEXITCODE)" }

Write-Host 'Setting the service to start automatically and immediately'
& sc.exe config $serviceName start= auto | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Could not set the start type (exit code $LASTEXITCODE)" }

# Restarting on failure is part of the service contract in ARCHITECTURE.md.
& sc.exe failure $serviceName reset= 86400 actions= restart/10000/restart/30000// | Out-Null

$query = (& sc.exe qc $serviceName) -join "`n"

if ($query -notmatch 'SERVICE_START_NAME\s*:\s*NT AUTHORITY\\LocalService') {
    throw "The service account is not LocalService. sc qc reported:`n$query"
}
if ($query -notmatch 'AUTO_START') {
    throw "The service does not start automatically. sc qc reported:`n$query"
}
if ($query -match 'AUTO_START\s*\(DELAYED\)') {
    throw "The service start is delayed. sc qc reported:`n$query"
}

Write-Host 'Starting the service'
Start-Service -Name $serviceName

$service = Get-Service -Name $serviceName
if ($service.Status -ne 'Running') {
    throw "The service is $($service.Status) instead of Running."
}

# A running service that never logs is not proof of anything, so wait for the first log line.
$log = Join-Path $InstallRoot 'logs\service.log'
$deadline = (Get-Date).AddSeconds(30)
while ((Get-Date) -lt $deadline) {
    if ((Test-Path -LiteralPath $log) -and (Get-Item -LiteralPath $log).Length -gt 0) { break }
    Start-Sleep -Seconds 2
}

Get-Service -Name $serviceName | Select-Object Name, Status, StartType | Format-Table -AutoSize
(& sc.exe qc $serviceName) | Select-String -Pattern 'SERVICE_START_NAME|START_TYPE'

Write-Host ''
Write-Host "Installed as $serviceAccount. Logs: $log"
if (Test-Path -LiteralPath $log) {
    Get-Content -LiteralPath $log -Tail 4
} else {
    Write-Warning "No log written yet. Check $(Join-Path $InstallRoot 'logs')."
}
Write-Host 'Reboot, then confirm the log continues and the service is Running.'
