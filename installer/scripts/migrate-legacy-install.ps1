<#
.SYNOPSIS
    Removes the old PingMonitor service registrations after an upgrade.

.DESCRIPTION
    The PulseMonitor 2.0 installer keeps the previous Inno AppId, so an upgrade from PingMonitor
    installs in its existing directory. This removes the old service names after their processes
    have been stopped and before the new database service is registered.
#>
#Requires -RunAsAdministrator
[CmdletBinding()]
param(
    [string]$InstallRoot = (Join-Path $env:ProgramFiles 'PulseMonitor')
)

$ErrorActionPreference = 'Stop'

function Wait-ServiceGone {
    param([string]$Name, [int]$Seconds = 15)

    for ($i = 0; $i -lt ($Seconds * 2); $i++) {
        if ($null -eq (Get-Service -Name $Name -ErrorAction SilentlyContinue)) {
            return $true
        }
        Start-Sleep -Milliseconds 500
    }
    return $false
}

foreach ($service in @(
    @{ Name = 'PingMonitor'; Wrapper = 'PingMonitorService.exe' },
    @{ Name = 'PingMonitorDatabase'; Wrapper = 'PingMonitorDatabase.exe' }
)) {
    $existing = Get-Service -Name $service.Name -ErrorAction SilentlyContinue
    if ($null -eq $existing) {
        continue
    }
    if ($existing.Status -ne 'Stopped') {
        throw "$($service.Name) is still running. Setup did not remove the legacy service."
    }

    $wrapper = Join-Path $InstallRoot $service.Wrapper
    if (Test-Path -LiteralPath $wrapper) {
        & $wrapper uninstall 2>&1 | Write-Host
    }
    if ($null -ne (Get-Service -Name $service.Name -ErrorAction SilentlyContinue)) {
        & sc.exe delete $service.Name 2>&1 | Write-Host
    }
    if (-not (Wait-ServiceGone -Name $service.Name)) {
        throw "$($service.Name) is still registered. A reboot may be needed before setup can continue."
    }
    Write-Host "Removed legacy service $($service.Name)."
}

& netsh.exe advfirewall firewall delete rule name="PingMonitor" 2>&1 | Out-Null
Write-Host 'Legacy PingMonitor services and firewall rule are removed.'
