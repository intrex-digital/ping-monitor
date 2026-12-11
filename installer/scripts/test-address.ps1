#>
# .SYNOPSIS
#     Checks that a dashboard address can actually be listened on by this machine.
#
# .DESCRIPTION
#     Exit codes:
#       0  the address is usable (0.0.0.0, 127.0.0.1, or one of this machine's IPv4 addresses)
#       1  the text is not an IPv4 address
#       2  it is a valid address but not one of this machine's addresses
#
#     A specific address that the machine does not own would make the service fail to bind at start
#     up, after a successful install. Catching it in the wizard is the difference between an error
#     the person can fix and a service that will not run.
#
# .EXAMPLE
#     pwsh -File installer/scripts/test-address.ps1 -Address 192.168.1.20
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Address
)

$candidate = $Address.Trim()

if ($candidate -eq '0.0.0.0') {
    Write-Host 'Listening on every interface.'
    exit 0
}

try {
    $parsed = [System.Net.IPAddress]::Parse($candidate)
} catch {
    Write-Host "The address '$candidate' is not an IPv4 address."
    exit 1
}

if ($parsed.AddressFamily -ne [System.Net.Sockets.AddressFamily]::InterNetwork) {
    Write-Host 'Only IPv4 addresses are supported. Use an IPv4 address or 0.0.0.0.'
    exit 1
}

if ($candidate -eq '127.0.0.1') {
    exit 0
}

$localAddresses = @(
    Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty IPAddress
)

if ($localAddresses -contains $candidate) {
    Write-Host "$candidate belongs to this machine."
    exit 0
}

Write-Host "This machine does not have the address $candidate. Its addresses are: $($localAddresses -join ', ')."
exit 2
