<#
.SYNOPSIS
    Reports whether a TCP port can be used on this machine.

.DESCRIPTION
    Exits 0 when nothing is listening on the port, and 1 when something is. The installer calls this
    before it accepts the port the user typed.

.EXAMPLE
    pwsh -File installer/scripts/test-port.ps1 -Port 59698
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][int]$Port
)

$listening = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue

if ($null -ne $listening) {
    Write-Host "Port $Port is already in use."
    exit 1
}

exit 0
