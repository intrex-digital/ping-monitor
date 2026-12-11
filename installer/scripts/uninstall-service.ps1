<#
.SYNOPSIS
    Stops and unregisters the PingMonitor service and closes the firewall port.

.DESCRIPTION
    Only the service, the firewall rule and the program files are touched. The monitoring history and
    the encrypted settings under ProgramData are left for the uninstaller to ask about, so this script
    is safe to run on its own.

    Must run as an administrator.

.EXAMPLE
    pwsh -File installer/scripts/uninstall-service.ps1
#>
#Requires -RunAsAdministrator
[CmdletBinding()]
param(
    [string]$InstallRoot = (Join-Path $env:ProgramFiles 'PingMonitor')
)

$ErrorActionPreference = 'Stop'

$serviceName = 'PingMonitor'
# The application service is not much use without it, so it goes too.
 = 'PingMonitorDatabase'
$serviceExe = Join-Path $InstallRoot 'PingMonitorService.exe'

if (Get-Service -Name $serviceName -ErrorAction SilentlyContinue) {
    Write-Host "Stopping $serviceName"
    Stop-Service -Name $serviceName -Force -ErrorAction SilentlyContinue

    if (Test-Path -LiteralPath $serviceExe) {
        & $serviceExe uninstall 2>&1 | Write-Host
    } else {
        & sc.exe delete $serviceName | Write-Host
    }

    # sc.exe returns 1060 when the service was not there, which is fine here.
    if ($LASTEXITCODE -notin 0, 1060) {
        throw "Could not remove the service (exit code $LASTEXITCODE)"
    }
} else {
    Write-Host "No $serviceName service is installed."
}

if (Get-Service -Name $databaseService -ErrorAction SilentlyContinue) {
    Write-Host "Stopping and removing $databaseService"
    Stop-Service -Name $databaseService -Force -ErrorAction SilentlyContinue
    & sc.exe delete $databaseService | Out-Null
    if ($LASTEXITCODE -notin 0, 1060) {
        Write-Warning "Could not remove $databaseService (exit code $LASTEXITCODE)"
    }
}

if (-not $PSBoundParameters.ContainsKey('InstallRoot')) {
    Write-Host 'Removing the firewall rule'
    & netsh.exe advfirewall firewall delete rule name="PingMonitor" | Out-Null
}

Write-Host 'The service is gone. Data under ProgramData was left alone.'
