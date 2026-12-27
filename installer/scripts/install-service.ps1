<#
.SYNOPSIS
    Installs PulseMonitor as an automatic Windows service running as LocalService.

.DESCRIPTION
    Registers the application with the WinSW wrapper and configures the account and start type that
    ARCHITECTURE.md requires, reads both back, opens the firewall and adds the desktop shortcut.

    It works in two situations, which is why it checks before copying:

      * from the installer, where [Files] has already placed the program and the wrapper in
        Program Files, and only the registration is left;
      * from a developer shell, where the build output still has to be copied and WinSW may have to
        be fetched.

    If any step after registration fails, the service is unregistered again, so the script can be run
    a second time without a half-installed service in the way.

    Must run as an administrator.

.EXAMPLE
    pwsh -File installer/scripts/install-service.ps1 -Port 59698
#>
#Requires -RunAsAdministrator
[CmdletBinding()]
param(
    [string]$InstallRoot = (Join-Path $env:ProgramFiles 'PulseMonitor'),
    [string]$DataRoot = (Join-Path $env:ProgramData 'PulseMonitor'),
    [string]$HostAddress = '0.0.0.0',
    [int]$Port = 59698,
    [switch]$SkipFirewall,
    [switch]$SkipShortcut
)
$ErrorActionPreference = 'Stop'

$serviceName = 'PulseMonitor'
$serviceAccount = 'NT AUTHORITY\LocalService'
# The well known SID for LocalService, so the grant works on any display language.
$localServiceSid = '*S-1-5-19'

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$appFolder = Join-Path $InstallRoot 'PulseMonitor'
$appExe = Join-Path $appFolder 'PulseMonitor.exe'
$wrapperExe = Join-Path $InstallRoot 'PulseMonitorService.exe'
$wrapperXml = Join-Path $InstallRoot 'PulseMonitorService.xml'

if ($Port -lt 1 -or $Port -gt 65535) {
    throw "Port $Port is not a valid TCP port."
}

if ([string]::IsNullOrWhiteSpace($HostAddress)) {
    $HostAddress = '0.0.0.0'
}

function Resolve-Template {
    # The installer lays the XML down next to the wrapper; a developer run uses the repository copy.
    if (Test-Path -LiteralPath $wrapperXml) { return $wrapperXml }

    $fromRepo = Join-Path $repoRoot 'installer\services\PulseMonitor.xml'
    if (Test-Path -LiteralPath $fromRepo) { return $fromRepo }

    throw 'PulseMonitorService.xml was not found next to the service wrapper or in the repository.'
}

function Wait-DashboardReady {
    # /healthz is loopback-only and reports whether the database and the engine are up. A service
    # that is "Running" but cannot reach its database is not installed, it is just alive.
    param([int]$Port, [int]$Seconds = 60)

    if (-not ('PulseMonitorTlsBypass' -as [type])) {
        Add-Type -TypeDefinition 'public static class PulseMonitorTlsBypass { public static bool Accept(object sender, System.Security.Cryptography.X509Certificates.X509Certificate cert, System.Security.Cryptography.X509Certificates.X509Chain chain, System.Net.Security.SslPolicyErrors errors) { return true; } }'
    }
    $acceptCallback = [PulseMonitorTlsBypass].GetMethod('Accept').CreateDelegate([System.Net.Security.RemoteCertificateValidationCallback])

    $previousCallback = [System.Net.ServicePointManager]::ServerCertificateValidationCallback
    $previousProtocol = [System.Net.ServicePointManager]::SecurityProtocol
    try {
        [System.Net.ServicePointManager]::SecurityProtocol = [System.Net.SecurityProtocolType]::Tls12
        [System.Net.ServicePointManager]::ServerCertificateValidationCallback = $acceptCallback

        for ($i = 0; $i -lt $Seconds; $i++) {
            try {
                $request = [System.Net.HttpWebRequest]::Create("https://127.0.0.1:$Port/healthz")
                $request.Timeout = 3000
                $request.ReadWriteTimeout = 3000
                $response = $request.GetResponse()
                try {
                    $reader = [System.IO.StreamReader]::new($response.GetResponseStream())
                    try {
                        $body = $reader.ReadToEnd() | ConvertFrom-Json
                        if ($body.status -eq 'ready') { return $true }
                    } finally {
                        $reader.Dispose()
                    }
                } finally {
                    $response.Dispose()
                }
            } catch {
                # Not listening yet, or answering 503 while the engine starts; both mean "keep waiting".
            }
            Start-Sleep -Seconds 1
        }
        return $false
    } finally {
        [System.Net.ServicePointManager]::ServerCertificateValidationCallback = $previousCallback
        [System.Net.ServicePointManager]::SecurityProtocol = $previousProtocol
    }
}

Write-Host "Installing to $InstallRoot"

if (-not (Test-Path -LiteralPath $appExe)) {
    $payload = Join-Path $repoRoot 'installer\output\PulseMonitor'
    if (-not (Test-Path -LiteralPath (Join-Path $payload 'PulseMonitor.exe'))) {
        throw "The application was not found at '$appExe'. Run installer/scripts/build-app.ps1 first."
    }

    Write-Host 'copying the built application'
    New-Item -ItemType Directory -Path $InstallRoot -Force | Out-Null
    Copy-Item -LiteralPath $payload -Destination $InstallRoot -Recurse -Force
}

if (-not (Test-Path -LiteralPath $wrapperExe)) {
    $winsw = Join-Path $repoRoot 'installer\services\bin\WinSW-x64.exe'
    if (-not (Test-Path -LiteralPath $winsw)) {
        Write-Host 'WinSW is missing; downloading it.'
        & (Join-Path $PSScriptRoot 'get-winsw.ps1')
        if ($LASTEXITCODE -ne 0) { throw 'Could not obtain WinSW.' }
    }
    Copy-Item -LiteralPath $winsw -Destination $wrapperExe -Force
}

if (Get-Service -Name $serviceName -ErrorAction SilentlyContinue) {
    # An upgrade leaves the service registered but stopped. Removing the old registration is required:
    # WinSW writes its configuration on install, and the new one has a different version and possibly a
    # different address or port. The database is untouched.
    Write-Host 'Removing the previous service registration so it picks up the new configuration'
    Stop-Service -Name $serviceName -Force -ErrorAction SilentlyContinue
    if (Test-Path -LiteralPath $wrapperExe) {
        & $wrapperExe uninstall 2>&1 | Write-Host
    }
    if ($null -ne (Get-Service -Name $serviceName -ErrorAction SilentlyContinue)) {
        & sc.exe delete $serviceName 2>&1 | Write-Host
    }

    for ($i = 0; $i -lt 30; $i++) {
        if ($null -eq (Get-Service -Name $serviceName -ErrorAction SilentlyContinue)) { break }
        Start-Sleep -Milliseconds 500
    }
    if ($null -ne (Get-Service -Name $serviceName -ErrorAction SilentlyContinue)) {
        throw "The previous $serviceName service could not be removed; a reboot may be needed."
    }
}

# Logs and the encrypted configuration live in ProgramData: Program Files is read only for
# LocalService, and a log file it cannot open stops the service at start up. The folder is restricted
# to the service accounts and administrators, so a standard user cannot read the host list or the logs.
Write-Host "Creating $DataRoot and giving LocalService write access"
New-Item -ItemType Directory -Path (Join-Path $DataRoot 'logs') -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $DataRoot 'config') -Force | Out-Null
New-Item -ItemType Directory -Path (Join-Path $DataRoot 'certs') -Force | Out-Null
# The inheritance change is applied to the folder only, then the grants recursively. Combining both
# with /T would strip inherited permissions from files that are currently open (the WinSW log of the
# running database service) and, if the grant for such a file fails, leave it with an empty list.
& icacls.exe $DataRoot /inheritance:r `
    /grant '*S-1-5-32-544:(OI)(CI)F' `
    /grant '*S-1-5-18:(OI)(CI)F' `
    /grant "${localServiceSid}:(OI)(CI)M" | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "Could not restrict $DataRoot (icacls exit code $LASTEXITCODE)"
}
& icacls.exe $DataRoot `
    /grant '*S-1-5-32-544:(OI)(CI)F' `
    /grant '*S-1-5-18:(OI)(CI)F' `
    /grant "${localServiceSid}:(OI)(CI)M" /T /Q | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "Could not give LocalService access to $DataRoot (icacls exit code $LASTEXITCODE)"
}

# WinSW reads its XML from the file named after the executable, so it is written next to the wrapper.
$template = Resolve-Template
$config = Get-Content -LiteralPath $template -Raw
$config = $config.Replace('{{HOST}}', $HostAddress)
$config = $config.Replace('{{PORT}}', $Port.ToString())
$config = $config.Replace('{{DATAROOT}}', $DataRoot)
Set-Content -LiteralPath $wrapperXml -Value $config -Encoding UTF8

Write-Host 'Registering the service'
& $wrapperExe install
if ($LASTEXITCODE -ne 0) { throw "WinSW install failed with exit code $LASTEXITCODE" }

try {
    # The account and the start type are set here rather than trusted to the wrapper's XML: the
    # WinSW build this project ships installed LocalSystem with a delayed start even when the XML
    # asked otherwise. Both are read back afterwards, so a wrong install fails loudly.
    #
    # `password= '""'` is deliberate. sc.exe wants the password as its own argument, and PowerShell
    # drops a plain empty string, leaving sc with `password=` and no value, which fails with
    # ERROR_INVALID_COMMAND_LINE (1639). Two quote characters survive as an argument.
    Write-Host "Setting the service account to $serviceAccount"
    # A built-in account is configured without a password; the explicit empty password is only a
    # fallback for builds that insist on the argument being present.
    & sc.exe config $serviceName obj= $serviceAccount | Out-Null
    if ($LASTEXITCODE -ne 0) {
        & sc.exe config $serviceName obj= $serviceAccount password= '""' | Out-Null
        if ($LASTEXITCODE -ne 0) {
            throw "Could not set the service account (exit code $LASTEXITCODE)"
        }
    }

    Write-Host 'Setting the service to start automatically'
    & sc.exe config $serviceName start= auto | Out-Null
    & sc.exe failure $serviceName reset= 86400 actions= restart/10000/restart/30000// | Out-Null

    $query = (& sc.exe qc $serviceName) -join "`n"
    $registered = Get-CimInstance Win32_Service -Filter "Name='$serviceName'"
    $startSid = $null
    try {
        $startSid = (New-Object System.Security.Principal.NTAccount($registered.StartName)).Translate(
            [System.Security.Principal.SecurityIdentifier]).Value
    } catch { }
    if ($startSid -ne 'S-1-5-19') {
        throw "The service account is not LocalService (start name: $($registered.StartName)). sc qc reported:`n$query"
    }
    if ($registered.StartMode -ne 'Auto') {
        throw "The service start type is $($registered.StartMode), not Auto. sc qc reported:`n$query"
    }
    if ($registered.DelayedAutoStart) {
        throw "The service start is delayed. sc qc reported:`n$query"
    }

    if (-not $SkipFirewall) {
        # Delete first even when the new configuration needs no rule: an upgrade from a LAN address to
        # loopback must close the port the previous install opened.
        & netsh.exe advfirewall firewall delete rule name="PulseMonitor" 2>&1 | Out-Null

        if ($HostAddress -eq '127.0.0.1') {
            # Nothing outside this machine can reach a loopback-only dashboard, so a firewall rule
            # would only widen the surface the person deliberately narrowed.
            Write-Host 'The dashboard listens on loopback only, so no firewall rule is needed.'
        } else {
            Write-Host "Opening the firewall for port $Port (domain, private and public profiles)"
            & netsh.exe advfirewall firewall add rule name="PulseMonitor" dir=in action=allow protocol=TCP localport=$Port profile=any | Out-Null
            if ($LASTEXITCODE -ne 0) { throw "Could not add the firewall rule (exit code $LASTEXITCODE)" }
        }
    }

    Write-Host 'Starting the service'
    # The application reads the DPAPI connection string at start up. Make sure the service account
    # can read the configuration even if the file predates the folder's access list.
    $configDir = Join-Path $DataRoot 'config'
    if (Test-Path -LiteralPath $configDir) {
        & icacls.exe $configDir /grant "${localServiceSid}:(OI)(CI)M" /T /Q | Out-Null
    }
    Start-Service -Name $serviceName
    Start-Sleep -Seconds 3

    $service = Get-Service -Name $serviceName
    if ($service.Status -ne 'Running') {
        throw "The service was $($service.Status) three seconds after starting. See $DataRoot\logs."
    }

    Write-Host 'Waiting for the dashboard and its database to report ready'
    if (-not (Wait-DashboardReady -Port $Port)) {
        $log = Join-Path $DataRoot 'logs\service.log'
        $tail = if (Test-Path -LiteralPath $log) {
            (Get-Content -LiteralPath $log -Tail 10) -join [Environment]::NewLine
        } else { '(no service log was written)' }
        throw "The service is running but the dashboard is not ready at https://127.0.0.1:$Port/. Its log says:`n$tail"
    }
} catch {
    Write-Warning "Install failed: $($_.Exception.Message)"
    if (Get-Service -Name $serviceName -ErrorAction SilentlyContinue) {
        Write-Host 'Removing the partly installed service so this script can be run again.'
        Stop-Service -Name $serviceName -Force -ErrorAction SilentlyContinue
        & $wrapperExe uninstall 2>&1 | Write-Host
    }
    throw
}

if (-not $SkipShortcut) {
    Write-Host 'Creating the desktop shortcut'
    $target = "https://localhost:$Port/"
    $shortcut = Join-Path ([Environment]::GetFolderPath('CommonDesktopDirectory')) 'PulseMonitor.url'
    Set-Content -LiteralPath $shortcut -Value "[InternetShortcut]`nURL=$target" -Encoding ASCII
}

Get-Service -Name $serviceName | Select-Object Name, Status, StartType | Format-Table -AutoSize
Write-Host ''
Write-Host "Installed. Dashboard: https://localhost:$Port/"
Write-Host "Logs: $DataRoot\logs"
Write-Host 'Reboot, then confirm the service is Running and the log continues.'
