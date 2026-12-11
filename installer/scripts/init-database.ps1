<#
.SYNOPSIS
    Creates and starts the private PostgreSQL instance that PingMonitor uses.

.DESCRIPTION
    Initialises a data directory under ProgramData, registers PostgreSQL as a Windows service running
    as LocalService, starts it, ensures the application role and database exist, and stores the
    connection string protected by Windows DPAPI so the application service can read it.

    PostgreSQL is registered as a service rather than started with pg_ctl for two reasons:

      * postgres.exe refuses to run with an administrative token ("Execution of PostgreSQL by a user
        with administrative permissions is not permitted"), and the installer runs as administrator,
        so a loose pg_ctl start fails on every machine;
      * the database must come back after a reboot, and only a service does that.

    Everything is written to logs\init-database.log, so a failure can be explained from the file.

    Must run as an administrator.

.EXAMPLE
    pwsh -File installer/scripts/init-database.ps1 -BinDir "C:\Program Files\PingMonitor\PostgreSQL\bin"
#>
#Requires -RunAsAdministrator
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$BinDir,
    [string]$DataRoot = (Join-Path $env:ProgramData 'PingMonitor'),
    # 0 means "use 15432 when it is free, otherwise the next free port". ARCHITECTURE.md promises the
    # database is not blocked by another instance already using the port.
    [int]$Port = 0,
    [string]$ServiceName = 'PingMonitorDatabase',
    [string]$ApplicationName = 'pingmonitor'
)

$ErrorActionPreference = 'Stop'

$logDir = Join-Path $DataRoot 'logs'
$logFile = Join-Path $logDir 'init-database.log'
$pgData = Join-Path $DataRoot 'pgdata'
$configDir = Join-Path $DataRoot 'config'
$pgLog = Join-Path $logDir 'postgres.log'
$superuserFile = Join-Path $configDir 'postgres-superuser.txt'
#: Written by 1.0.x and no longer used: the application password is generated in memory and only the
#: DPAPI-protected connection string is kept. Removed so a plaintext secret does not outlive setup.
$legacyPasswordFile = Join-Path $configDir 'application-password.txt'

New-Item -ItemType Directory -Path $logDir -Force | Out-Null
New-Item -ItemType Directory -Path $configDir -Force | Out-Null
Remove-Item -LiteralPath $legacyPasswordFile -Force -ErrorAction SilentlyContinue

$transcript = $false
try {
    Start-Transcript -Path $logFile -Append -Force | Out-Null
    $transcript = $true
} catch {
    Write-Warning "could not start the log transcript: $($_.Exception.Message)"
}

function Write-Step {
    param([string]$Message)
    Write-Host ''
    Write-Host "== $Message"
}

function Fail {
    param([string]$Message)
    Write-Host "FAILED: $Message"
    Write-Host "Full log: $logFile"
    exit 1
}

function Show-LogTail {
    param([int]$Lines = 12)
    if (-not (Test-Path -LiteralPath $logFile)) { return '' }
    $tail = Get-Content -LiteralPath $logFile -Tail $Lines -ErrorAction SilentlyContinue
    if ($null -eq $tail) { return '' }
    return ($tail -join [Environment]::NewLine)
}

function New-Secret {
    param([int]$Length = 32)
    -join ((48..57) + (65..90) + (97..122) | Get-Random -Count $Length | ForEach-Object { [char]$_ })
}

function Read-Secret {
    param([string]$Path, [int]$Length = 32)
    if (Test-Path -LiteralPath $Path) {
        $value = (Get-Content -LiteralPath $Path -Raw).Trim()
        if ($value) { return $value }
    }
    $value = New-Secret -Length $Length
    Set-Content -LiteralPath $Path -Value $value -NoNewline -Encoding ascii
    return $value
}

function Test-PortFree {
    param([int]$Candidate)
    $listener = $null
    try {
        $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Candidate)
        $listener.Start()
        return $true
    } catch {
        return $false
    } finally {
        if ($null -ne $listener) { $listener.Stop() }
    }
}

function Resolve-Port {
    param([int]$Preferred, [string]$Conf)
    # An existing cluster keeps the port it was created with, even when the caller passes 0.
    if (Test-Path -LiteralPath $Conf) {
        $match = Select-String -LiteralPath $Conf -Pattern '^\s*port\s*=\s*(\d+)' | Select-Object -Last 1
        if ($match) {
            $fromConf = [int]$match.Matches[0].Groups[1].Value
            Write-Host "the existing cluster uses port $fromConf"
            return $fromConf
        }
    }

    $start = if ($Preferred -gt 0) { $Preferred } else { 15432 }
    for ($candidate = $start; $candidate -lt ($start + 20); $candidate++) {
        if (Test-PortFree -Candidate $candidate) { return $candidate }
        Write-Host "port $candidate is in use; trying the next one"
    }
    Fail "no free port between $start and $($start + 19) for the database"
}

function Restrict-ToAdministrators {
    param([string]$Path)
    # The superuser password is only needed by an administrator re-running this script, so the file
    # is limited to Administrators and SYSTEM rather than left readable by every account.
    & icacls.exe $Path /inheritance:r /grant '*S-1-5-32-544:F' /grant '*S-1-5-18:F' | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "icacls could not restrict $Path (exit $LASTEXITCODE)"
    }
}

function Wait-Ready {
    param([string]$PgIsReady, [int]$Seconds = 30)
    for ($i = 0; $i -lt ($Seconds * 2); $i++) {
        Start-Sleep -Milliseconds 500
        & $PgIsReady -h 127.0.0.1 -p $Port -q 2>$null
        if ($LASTEXITCODE -eq 0) { return $true }
    }
    return $false
}

try {
    Write-Step 'checking the machine'
    $initdb = Join-Path $BinDir 'initdb.exe'
    $psql = Join-Path $BinDir 'psql.exe'
    $pgIsReady = Join-Path $BinDir 'pg_isready.exe'
    $postgres = Join-Path $BinDir 'postgres.exe'
    # -BinDir is {app}\PostgreSQL\bin, so {app} is two levels up: the program files folder, not
    # ProgramData. The application and the WinSW wrapper both live there.
    $appRoot = Split-Path -Path (Split-Path -Path $BinDir -Parent) -Parent
    $applicationExe = Join-Path $appRoot 'PingMonitor\PingMonitor.exe'
    $winSwSource = Join-Path $appRoot 'PingMonitorService.exe'

    foreach ($required in @($initdb, $psql, $postgres, $pgIsReady)) {
        if (-not (Test-Path -LiteralPath $required)) {
            Fail "$required was not found. The PostgreSQL files did not install correctly."
        }
    }
    if (-not (Test-Path -LiteralPath $applicationExe)) {
        Fail "the application was not found at $applicationExe"
    }

    # PostgreSQL will not start without the Visual C++ runtime. The setup installs it before this
    # script runs; the check stays here so a manual run fails with a sentence, not a bare start error.
    $missingRuntime = @('vcruntime140.dll', 'vcruntime140_1.dll', 'msvcp140.dll') |
        Where-Object { -not (Test-Path -LiteralPath (Join-Path $env:SystemRoot "System32\$_")) }
    if ($missingRuntime) {
        Fail "The Microsoft Visual C++ runtime is missing ($($missingRuntime -join ', ')). Install vc_redist.x64.exe, which the setup bundles, and run this script again."
    }
    Write-Host 'the runtime is present'

    Write-Step "preparing $pgData"
    $confFile = Join-Path $pgData 'postgresql.conf'
    $Port = Resolve-Port -Preferred $Port -Conf $confFile
    Write-Host "database port: $Port"
    if (-not (Test-Path -LiteralPath (Join-Path $pgData 'PG_VERSION'))) {
        if (Test-Path -LiteralPath $pgData) {
            Write-Host 'removing a partial data directory from an earlier attempt'
            Remove-Item -LiteralPath $pgData -Recurse -Force -ErrorAction SilentlyContinue
        }

        $superuserPassword = New-Secret
        Set-Content -LiteralPath $superuserFile -Value $superuserPassword -NoNewline -Encoding ascii
        Restrict-ToAdministrators -Path $superuserFile

        $passwordFile = Join-Path $env:TEMP ("pingmonitor-super-{0}.txt" -f ([guid]::NewGuid().ToString('N')))
        try {
            Set-Content -LiteralPath $passwordFile -Value $superuserPassword -NoNewline -Encoding ascii
            Write-Host 'initialising the database'
            $initdbArgs = @(
                '-D', $pgData, '-U', 'postgres',
                '--auth-local=scram-sha-256', '--auth-host=scram-sha-256',
                "--pwfile=$passwordFile", '-E', 'UTF8', '--locale=C'
            )
            & $initdb @initdbArgs 2>&1 | ForEach-Object { Write-Host $_ }
            if ($LASTEXITCODE -ne 0) { Fail "initdb failed with exit code $LASTEXITCODE" }
        } finally {
            Remove-Item -LiteralPath $passwordFile -Force -ErrorAction SilentlyContinue
        }

        # The port and the listening address live in postgresql.conf, so the service needs no
        # arguments beyond the data directory and there is no quoting to get wrong.
        Add-Content -LiteralPath (Join-Path $pgData 'postgresql.conf') -Encoding utf8 -Value @"

# PingMonitor: private instance, this machine only.
port = $Port
listen_addresses = '127.0.0.1'
"@
        Write-Host "configured port $Port on 127.0.0.1"
    } else {
        Write-Host 'the data directory already exists, so it was left alone'

        # A previous attempt may have stopped between initdb and writing the configuration. Repair
        # that instead of leaving PostgreSQL on its default port while the installer expects $Port.
        $confPath = Join-Path $pgData 'postgresql.conf'
        $missing = @()
        if (-not (Select-String -LiteralPath $confPath -Pattern '^\s*port\s*=' -Quiet)) {
            $missing += "port = $Port"
        }
        if (-not (Select-String -LiteralPath $confPath -Pattern '^\s*listen_addresses\s*=' -Quiet)) {
            $missing += "listen_addresses = '127.0.0.1'"
        }
        if ($missing.Count -gt 0) {
            Add-Content -LiteralPath $confPath -Encoding utf8 -Value ("`n# PingMonitor: repaired by a re-run.`n" + ($missing -join "`n"))
            Write-Host "repaired the configuration: $($missing -join ', ')"
        }
    }

    Write-Step 'giving LocalService access'
    # The database and the application both run as LocalService. *S-1-5-19 is that account's well known
    # SID, so this works whatever the display language is. The folder holds the database, the logs and
    # the encrypted credentials, so the inherited "Users: read" on ProgramData is removed: a standard
    # user must not be able to read the monitored network map.
    & icacls.exe $DataRoot /inheritance:r `
        /grant '*S-1-5-32-544:(OI)(CI)F' `
        /grant '*S-1-5-18:(OI)(CI)F' `
        /grant '*S-1-5-19:(OI)(CI)M' /T /Q | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "icacls could not restrict $DataRoot (exit $LASTEXITCODE)"
    }

    # The configuration folder holds the DPAPI blob and the superuser password file. Only the two
    # service accounts and administrators may read it; LocalService needs modify so the application
    # can write the blob on a re-run.
    & icacls.exe $configDir /inheritance:r /grant '*S-1-5-32-544:(OI)(CI)F' /grant '*S-1-5-18:(OI)(CI)F' /grant '*S-1-5-19:(OI)(CI)M' | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "icacls could not restrict $configDir (exit $LASTEXITCODE)"
    }

    Write-Step "registering the $ServiceName service"
    # PostgreSQL 16 and later removed the built-in Windows service entry point ("runservice"), so
    # pg_ctl register and an sc.exe binPath both fail. The shipped WinSW wrapper hosts postgres.exe
    # instead, which also means the database runs as LocalService rather than with the installer's
    # administrative token -- postgres.exe refuses to start with one.
    if (-not (Test-Path -LiteralPath $winSwSource)) {
        Fail "the service wrapper was not found at $winSwSource"
    }
    $wrapperExe = Join-Path $appRoot 'PingMonitorDatabase.exe'
    $wrapperXml = Join-Path $appRoot 'PingMonitorDatabase.xml'
    Copy-Item -LiteralPath $winSwSource -Destination $wrapperExe -Force

    $xml = @"
<service>
  <id>$ServiceName</id>
  <name>PingMonitor Database</name>
  <description>The private PostgreSQL instance used by PingMonitor.</description>
  <executable>%BASE%\PostgreSQL\bin\postgres.exe</executable>
  <arguments>-D "$pgData"</arguments>
  <workingdirectory>%BASE%\PostgreSQL\bin</workingdirectory>
  <startmode>Automatic</startmode>
  <stoptimeout>60 sec</stoptimeout>
  <logpath>$logDir</logpath>
  <log mode="roll-by-size">
    <sizeThreshold>5120</sizeThreshold>
    <keepFiles>4</keepFiles>
  </log>
</service>
"@
    Set-Content -LiteralPath $wrapperXml -Value $xml -Encoding UTF8

    $existing = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
    if ($null -ne $existing) {
        Write-Host 'removing the previous service so it picks up the new configuration'
        & $wrapperExe stop 2>$null | Out-Null
        & $wrapperExe uninstall 2>$null | Out-Null
        Start-Sleep -Seconds 2
    }

    & $wrapperExe install | ForEach-Object { Write-Host $_ }
    if ($LASTEXITCODE -ne 0) { Fail "the service wrapper could not register the service (exit code $LASTEXITCODE)" }

    # LocalService, not LocalSystem: postgres.exe refuses to run with an administrative token.
    # `password= '""'` is deliberate -- PowerShell drops a plain empty string and sc then fails with
    # ERROR_INVALID_COMMAND_LINE, while two quote characters survive as an argument.
    # A built-in account is configured without a password; sc.exe wants the password as its own
    # argument and PowerShell drops a plain empty string, so the second form is tried as a fallback.
    # On some builds the first form is the only one accepted, on others the second, so both are tried
    # and the result is verified rather than assumed.
    & sc.exe config $ServiceName obj= 'NT AUTHORITY\LocalService' | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'the plain form was refused; trying with an explicit empty password'
        & sc.exe config $ServiceName obj= 'NT AUTHORITY\LocalService' password= '""' | Out-Null
    }
    $query = (& sc.exe qc $ServiceName) -join "`n"
    if ($query -notmatch 'LocalService') {
        Fail "could not set the service account. sc qc says:`n$query"
    }
    & sc.exe config $ServiceName start= auto | Out-Null
    & sc.exe failure $ServiceName reset= 86400 actions= restart/60000/restart/60000// | Out-Null
    & sc.exe description $ServiceName 'The private PostgreSQL instance used by PingMonitor.' | Out-Null

    Write-Step 'starting the database'
    & $wrapperExe start 2>$null | Out-Null
    & sc.exe start $ServiceName 2>$null | Out-Null
    if (-not (Wait-Ready -PgIsReady $pgIsReady)) {
        $tail = ''
        if (Test-Path -LiteralPath $pgLog) { $tail = (Get-Content -LiteralPath $pgLog -Tail 20) -join [Environment]::NewLine }
        Fail "the database did not accept connections within 30 seconds. Its log says:`n$tail"
    }
    Write-Host "the database is accepting connections on 127.0.0.1:$Port"

    Write-Step 'creating the role and database'
    $superuserPassword = Read-Secret -Path $superuserFile
    # Generated in memory only: the DPAPI-protected connection string is the one copy that is kept.
    $applicationPassword = New-Secret -Length 40

    $env:PGPASSWORD = $superuserPassword
    try {
        $roleExists = & $psql -h 127.0.0.1 -p $Port -U postgres -d postgres -tAc "select 1 from pg_roles where rolname = '$application'"
        if ($LASTEXITCODE -ne 0) { Fail "the database could not be reached as postgres (exit code $LASTEXITCODE)" }

        if ($roleExists -ne '1') {
            & $psql -h 127.0.0.1 -p $Port -U postgres -d postgres -v ON_ERROR_STOP=1 -c "CREATE ROLE $application LOGIN PASSWORD '$applicationPassword';" 2>&1 | ForEach-Object { Write-Host $_ }
            if ($LASTEXITCODE -ne 0) { Fail "creating the role failed with exit code $LASTEXITCODE" }
        } else {
            # Keeps the role in step with the password the stored connection string uses, which is
            # what makes a re-run of this script repair an interrupted install.
            & $psql -h 127.0.0.1 -p $Port -U postgres -d postgres -v ON_ERROR_STOP=1 -c "ALTER ROLE $application PASSWORD '$applicationPassword';" 2>&1 | ForEach-Object { Write-Host $_ }
            if ($LASTEXITCODE -ne 0) { Fail "updating the role password failed with exit code $LASTEXITCODE" }
            Write-Host 'the role already existed and its password was set'
        }

        # A separate call, deliberately: psql wraps one -c string in a single transaction, and
        # CREATE DATABASE cannot run inside a transaction.
        $databaseExists = & $psql -h 127.0.0.1 -p $Port -U postgres -d postgres -tAc "select 1 from pg_database where datname = '$application'"
        if ($databaseExists -ne '1') {
            & $psql -h 127.0.0.1 -p $Port -U postgres -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE $application OWNER $application;" 2>&1 | ForEach-Object { Write-Host $_ }
            if ($LASTEXITCODE -ne 0) { Fail "creating the database failed with exit code $LASTEXITCODE" }
        } else {
            Write-Host 'the database already exists'
        }
    } finally {
        Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    }

    Write-Step 'storing the protected connection string'
    $urlFile = Join-Path $env:TEMP ("pingmonitor-url-{0}.txt" -f ([guid]::NewGuid().ToString('N')))
    try {
        $url = "postgresql+asyncpg://${application}:${applicationPassword}@127.0.0.1:${Port}/${application}"
        Set-Content -LiteralPath $urlFile -Value $url -NoNewline -Encoding ascii
        & $applicationExe --store-database-url --url-file $urlFile 2>&1 | ForEach-Object { Write-Host $_ }
        if ($LASTEXITCODE -ne 0) { Fail "storing the connection string failed with exit code $LASTEXITCODE" }
    } finally {
        Remove-Item -LiteralPath $urlFile -Force -ErrorAction SilentlyContinue
    }

    Write-Step 'applying the database schema'
    & $applicationExe --migrate 2>&1 | ForEach-Object { Write-Host $_ }
    if ($LASTEXITCODE -ne 0) { Fail "the migration failed with exit code $LASTEXITCODE" }

    Write-Host ''
    Write-Host "Database ready on 127.0.0.1:$Port as the $ServiceName service."
    Write-Host "Log: $logFile"
    exit 0
} catch {
    Fail "$($_.Exception.Message)"
} finally {
    if ($transcript) { try { Stop-Transcript | Out-Null } catch { } }
}
