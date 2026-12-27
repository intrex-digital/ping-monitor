<#
.SYNOPSIS
    Downloads the Windows Service Wrapper that runs the PulseMonitor service.

.DESCRIPTION
    WinSW wraps PulseMonitorService.exe so that Windows sees a normal service: it registers the
    service, restarts it on failure and passes the environment through to the child process.

    The binary is not kept in the repository. The download is pinned to the version and SHA256
    that were tested, so a changed download is refused rather than trusted.

.EXAMPLE
    pwsh -File installer/scripts/get-winsw.ps1
#>
[CmdletBinding()]
param(
    [string]$Destination = '',

    # WinSW 2.14.2 is the version this project was built and tested against.
    [string]$Url = 'https://github.com/winsw/winsw/releases/download/v2.14.2/WinSW-x64.exe',
    [string]$Sha256 = '77bc980a0ad882ada588d7682ad4281fcdf4a540e6dd599e35d3a28d1f622448'
)

$ErrorActionPreference = 'Stop'

if (-not $Destination) {
    $Destination = Join-Path $PSScriptRoot '..\services\bin\WinSW-x64.exe'
}

$target = [IO.Path]::GetFullPath($Destination)

if (Test-Path -LiteralPath $target) {
    $existing = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($existing -eq $Sha256.ToLowerInvariant()) {
        Write-Host "WinSW already present at $target"
        return
    }
    Write-Host 'Existing WinSW does not match the pinned hash; downloading it again.'
}

New-Item -ItemType Directory -Path (Split-Path $target) -Force | Out-Null

Write-Host "Downloading WinSW from $Url"
Invoke-WebRequest -Uri $Url -OutFile $target -UseBasicParsing

$actual = (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actual -ne $Sha256.ToLowerInvariant()) {
    Remove-Item -LiteralPath $target -Force
    throw "WinSW hash mismatch. Expected $Sha256 but got $actual."
}

Write-Host "WinSW saved to $target"
