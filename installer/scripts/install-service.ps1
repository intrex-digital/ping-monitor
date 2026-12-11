<#
.SYNOPSIS
    Installs PingMonitor as an automatic Windows service running as LocalService.

.DESCRIPTION
    Copies the application and the WinSW wrapper into Program Files, keeps data and logs under
    ProgramData where LocalService can write them, registers the service, forces the account and start
    type that ARCHITECTURE.md requires, opens the firewall for the web port, adds the desktop shortcut
    and starts the service.

    If any step after registration fails, the service is unregistered again, so the script can be run
    a second time without a half-installed service in the way.

    Must run as an administrator.

.EXAMPLE
    pwsh -File installer/scripts/install-service.ps1 -Port 59698
#>
#Requires -RunAsAdministrator
[CmdletBinding()]
param(
    [string]$InstallRoot = (Join-Path $env:ProgramFiles 'PingMonitor'),
    [string]$DataRoot = (Join-Path $env:ProgramData 'PingMonitor'),
    [string]$HostAddress = '0.0.0.0',
    [int]$Port = 59698,
    [switch]$SkipFirewall,
    [switch]$SkipShortcut
)

$ErrorActionPreference = 'Stop'

$serviceName = 'PingMonitor'
$serviceAccount = 'NT AUTHORITY\LocalService'
# The well known SID for LocalService, so the grant works on any display language.
$localServiceSid = '*S-1-5-19'

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$payload = Join-Path $repoRoot 'installer\output\PingMonitor'
$winsw = Join-Path $repoRoot 'installer\services\bin\WinSW-x64.exe'
$template = Join-Path $repoRoot 'installer\services\PingMonitor.xml'

if (-not (Test-Path -LiteralPath (Join-Path $payload 'PingMonitor.exe'))) {
    throw 'The application payload is missing. Run installer/scripts/build-app.ps1 first.'
}

if (-not (Test-Path -LiteralPath $winsw)) {
    Write-Host 'WinSW is missing; downloading it.'
    & (Join-Path $PSScriptRoot 'get-winsw.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'Could not obtain WinSW.' }
}

if (Get-Service -Name $serviceName -ErrorAction SilentlyContinue) {
    throw "A service named $serviceName already exists. Run 'installer/scripts/uninstall-service.ps1' first, then run this script again."
}

Write-Host "Installing the program to $InstallRoot"
New-Item -ItemType Directory -Path $InstallRoot -Force | Out-Null
Copy-Item -LiteralPath $payload -Destination $InstallRoot -Recurse -Force
Copy-Item -LiteralPath $winsw -Destination (Join-Path $InstallRoot 'PingMonitorService.exe') -Force

# Logs and the encrypted configuration live in ProgramData: Program Files is read only for
# LocalService, and a log file it cannot open stops the service at start up.
Write-Host "Creating $DataRoot and giving LocalService write access"
New-Item -ItemType Directory -Path (Join-Path $DataRoot 'logs') -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $DataRoot 'config') -Force | Out-Null
& icacls.exe $DataRoot /grant "${localServiceSid}:(OI)(CI)M" /T /Q | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "Could not grant LocalService access to $DataRoot (icacls exit code $LASTEXITCODE)"
}

# WinSW reads its XML from the file named after the executable.
$config = Get-Content -LiteralPath $template -Raw
$config = $config.Replace('{{HOST}}', $HostAddress)
$config = $config.Replace('{{PORT}}', $Port.ToString())
$config = $config.Replace('{{DATAROOT}}', $DataRoot)
Set-Content -LiteralPath (Join-Path $InstallRoot 'PingMonitorService.xml') -Value $config -Encoding UTF8

$serviceExe = Join-Path $InstallRoot 'PingMonitorService.exe'

Write-Host 'Registering the service'
& $serviceExe install
if ($LASTEXITCODE -ne 0) { throw "WinSW install failed with exit code $LASTEXITCODE" }

try {
    # The account and the start type are set here rather than trusted to the wrapper's XML: the
    # WinSW build this project ships installed LocalSystem with a delayed start even when the XML
    # asked otherwise. Both are read back afterwards, so a wrong install fails loudly.
    #
    # `password= '""'` is deliberate. `sc.exe` wants the password as its own argument, and
    # PowerShell drops a plain empty string, leaving `sc` with `password=` and no value, which fails
    # with ERROR_INVALID_COMMAND_LINE (1639). Two quote characters survive as an argument.
    Write-Host "Setting the service account to $serviceAccount"
    $accountOutput = & sc.exe config $serviceName obj= $serviceAccount password= '""' 2>&1
    if ($LASTEXITCODE -ne 0) {
        throw "Could not set the service account (exit code $LASTEXITCODE): $($accountOutput -join ' ')"
    }

    Write-Host 'Setting the service to start automatically and immediately'
    & sc.exe config $serviceName start= auto | Out-Null
    & sc.exe failure $serviceName reset= 86400 actions= restart/10000/restart/30000// | Out-Null

    $query = (& sc.exe qc $serviceName) -join "`n"
    if ($query -notmatch 'SERVICE_START_NAME\s*:\s*NT AUTHORITY\\LocalService') {
        throw "The service account is not LocalService. sc qc reported:`n$query"
    }
    if ($query -match 'AUTO_START\s*\(DELAYED\)') {
        throw "The service start is delayed. sc qc reported:`n$query"
    }

    if (-not $SkipFirewall) {
        Write-Host "Opening the firewall for port $Port"
        & netsh.exe advfirewall firewall delete rule name="PingMonitor" | Out-Null
        & netsh.exe advfirewall firewall add rule name="PingMonitor" dir=in action=allow protocol=TCP localport=$Port profile=domain,private | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "Could not add the firewall rule (exit code $LASTEXITCODE)" }
    }

    Write-Host 'Starting the service'
    Start-Service -Name $serviceName
    Start-Sleep -Seconds 5

    $service = Get-Service -Name $serviceName
    if ($service.Status -ne 'Running') {
        throw "The service was $($service.Status) five seconds after starting. See $DataRoot\logs."
    }
} catch {
    Write-Warning "Install failed: $($_.Exception.Message)"
    if (Get-Service -Name $serviceName -ErrorAction SilentlyContinue) {
        Write-Host 'Removing the partly installed service so this script can be run again.'
        & $serviceExe uninstall 2>&1 | Write-Host
    }
    throw
}

if (-not $SkipShortcut) {
    Write-Host 'Creating the desktop shortcut'
    $target = "http://localhost:$Port/"
    $shortcut = Join-Path ([Environment]::GetFolderPath('CommonDesktopDirectory')) 'PingMonitor.url'
    Set-Content -LiteralPath $shortcut -Value "[InternetShortcut]`nURL=$target" -Encoding ASCII
}

Get-Service -Name $serviceName | Select-Object Name, Status, StartType | Format-Table -AutoSize
Write-Host ''
Write-Host "Installed. Dashboard: http://localhost:$Port/"
Write-Host "Logs: $DataRoot\logs"
Write-Host 'Reboot, then confirm the service is Running and the log continues.'
