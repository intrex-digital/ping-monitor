<#
# .SYNOPSIS
#     Stops and unregisters the PulseMonitor services and closes the firewall port.
#
# .DESCRIPTION
#     Removes both the application service (PulseMonitor) and the database service
#     (PulseMonitorDatabase). It is idempotent: a service that is not installed is skipped, so it can
#     be run from the uninstaller, from a failed install, or by hand.
#
#     Only the services and the firewall rule are touched. The monitoring history and the encrypted
#     settings under ProgramData are left for the uninstaller to ask about.
#
#     Must run as an administrator.
#
# .EXAMPLE
#     pwsh -File installer/scripts/uninstall-service.ps1
#>
#Requires -RunAsAdministrator
[CmdletBinding()]
param(
    [string]$InstallRoot = (Join-Path $env:ProgramFiles 'PulseMonitor')
)

$ErrorActionPreference = 'Stop'

# The database service first: the application service depends on it, and Windows refuses to delete a
# service another service still depends on.
$services = @(
    @{ Name = 'PulseMonitor'; Wrapper = 'PulseMonitorService.exe' },
    @{ Name = 'PulseMonitorDatabase'; Wrapper = 'PulseMonitorDatabase.exe' }
)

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

$failed = @()

foreach ($service in $services) {
    $name = $service.Name
    $existing = Get-Service -Name $name -ErrorAction SilentlyContinue
    if ($null -eq $existing) {
        Write-Host "No $name service is installed."
        continue
    }

    Write-Host "Stopping $name"
    Stop-Service -Name $name -Force -ErrorAction SilentlyContinue

    # The WinSW wrapper unregisters cleanly when it is still there; sc.exe is the fallback for an
    # install that stopped before the wrapper was copied.
    $wrapper = Join-Path $InstallRoot $service.Wrapper
    if (Test-Path -LiteralPath $wrapper) {
        & $wrapper uninstall 2>&1 | Write-Host
    }
    if ($null -ne (Get-Service -Name $name -ErrorAction SilentlyContinue)) {
        & sc.exe delete $name 2>&1 | Write-Host
    }

    if (-not (Wait-ServiceGone -Name $name)) {
        $failed += $name
    }
}

Write-Host 'Removing the firewall rule'
& netsh.exe advfirewall firewall delete rule name="PulseMonitor" 2>&1 | Out-Null

if ($failed.Count -gt 0) {
    throw "The service(s) $($failed -join ', ') are still registered. A reboot may be needed before they can be removed."
}

Write-Host 'The services are gone. Data under ProgramData was left alone.'
exit 0
