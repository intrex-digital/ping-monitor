<#
.SYNOPSIS
    Reports whether a TCP port can be used on this machine.

.DESCRIPTION
    Exits 0 when nothing is listening on the port, and 1 when something is. The installer calls this
    before it accepts the port the user typed. During an upgrade, a listener owned by the installed
    PulseMonitor or PingMonitor executable is allowed; unrelated listeners remain a conflict.

.EXAMPLE
    pwsh -File installer/scripts/test-port.ps1 -Port 59698
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][int]$Port,
    [string]$AllowedExecutables = ''
)

$allowedPaths = @(
    $AllowedExecutables -split '\|' |
        Where-Object { -not [string]::IsNullOrWhiteSpace($_) } |
        ForEach-Object { [System.IO.Path]::GetFullPath($_) }
)

$connections = @()
try {
    $connections = @(Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction Stop)
} catch {
    if ($_.FullyQualifiedErrorId -notlike 'CmdletizationQuery_NotFound,Get-NetTCPConnection*') {
        throw
    }
}

foreach ($connection in $connections) {
    $process = Get-CimInstance -ClassName Win32_Process `
        -Filter "ProcessId = $($connection.OwningProcess)" -ErrorAction SilentlyContinue
    $processPath = if ($process -and $process.ExecutablePath) {
        [System.IO.Path]::GetFullPath($process.ExecutablePath)
    } else {
        ''
    }

    if ($processPath -and $allowedPaths -contains $processPath) {
        continue
    }

    $owner = if ($processPath) { $processPath } else { "PID $($connection.OwningProcess)" }
    Write-Host "Port $Port is already in use by $owner."
    exit 1
}

exit 0
