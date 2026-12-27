#>
# .SYNOPSIS
#     Stops the PulseMonitor services without unregistering them.
#
# .DESCRIPTION
#     The installer calls this before it replaces the program files of an existing installation.
#     Replacing a running executable fails with "file in use", and on Windows a running service cannot
#     be overwritten. Both the current and pre-rebrand service names are stopped.
#
#     Must run as an administrator.
#
# .EXAMPLE
#     pwsh -File installer/scripts/stop-services.ps1
#>
#Requires -RunAsAdministrator
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

# Application first, then its database, so neither is left talking to a half-stopped dependency.
foreach ($name in @('PulseMonitor', 'PingMonitor', 'PulseMonitorDatabase', 'PingMonitorDatabase')) {
    $service = Get-Service -Name $name -ErrorAction SilentlyContinue
    if ($null -eq $service) {
        continue
    }
    if ($service.Status -eq 'Stopped') {
        Write-Host "$name is already stopped."
        continue
    }

    Write-Host "Stopping $name"
    Stop-Service -Name $name -Force -ErrorAction SilentlyContinue

    # Wait for the SCM to report it stopped, so the file copy cannot race the shutdown.
    for ($i = 0; $i -lt 60; $i++) {
        $service.Refresh()
        if ($service.Status -eq 'Stopped') { break }
        Start-Sleep -Milliseconds 500
    }
    if ($service.Status -ne 'Stopped') {
        throw "$name did not stop within 30 seconds."
    }
}

Write-Host 'The services are stopped.'
exit 0
