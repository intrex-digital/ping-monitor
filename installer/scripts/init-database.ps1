<#
.SYNOPSIS
    Creates and starts the private PostgreSQL instance that PulseMonitor uses.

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
    pwsh -File installer/scripts/init-database.ps1 -BinDir "C:\Program Files\PulseMonitor\PostgreSQL\bin"
#>
#Requires -RunAsAdministrator
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$BinDir,
    [string]$DataRoot = (Join-Path $env:ProgramData 'PulseMonitor'),
    # 0 means "use 15432 when it is free, otherwise the next free port". ARCHITECTURE.md promises the
    # database is not blocked by another instance already using the port.
    [int]$Port = 0,
    [string]$ServiceName = 'PulseMonitorDatabase',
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


function Grant-DataRoot {
    # LocalService owns the database; administrators still need access to run this script and to
    # back up. The inherited "Users: read" on ProgramData is removed: a standard user must not be
    # able to read the monitored network map or the database.
    #
    # The inheritance change is applied to the folder only, then the grants are applied recursively.
    # Doing both in one /T pass would remove inherited permissions from files that are currently open
    # (the installer's own log files) and, if the grant for such a file fails, leave it with an empty
    # access list that even an administrator cannot read.
    & icacls.exe $DataRoot /inheritance:r `
        /grant '*S-1-5-32-544:(OI)(CI)F' `
        /grant '*S-1-5-18:(OI)(CI)F' `
        /grant '*S-1-5-19:(OI)(CI)M' | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Fail "icacls could not restrict $DataRoot (exit $LASTEXITCODE)."
    }

    & icacls.exe $DataRoot `
        /grant '*S-1-5-32-544:(OI)(CI)F' `
        /grant '*S-1-5-18:(OI)(CI)F' `
        /grant '*S-1-5-19:(OI)(CI)M' /T /Q | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Fail "icacls could not give LocalService access to $DataRoot (exit $LASTEXITCODE)."
    }
}

function Invoke-Application {
    # Runs the packaged application as a native process with its output redirected to files.
    # PowerShell 5.1 turns a native program's stderr into a terminating error when
    # ErrorActionPreference is Stop (Alembic logs to stderr), so `2>&1 |` would abort a successful
    # migration. Start-Process captures both streams separately and returns the exit code.
    param(
        [Parameter(Mandatory = $true)][string]$Arguments,
        [Parameter(Mandatory = $true)][string]$LogName
    )

    $stdout = Join-Path $logDir ($LogName + '.out')
    $stderr = Join-Path $logDir ($LogName + '.err')
    $process = Start-Process -FilePath $applicationExe -ArgumentList $Arguments `
        -RedirectStandardOutput $stdout -RedirectStandardError $stderr -Wait -PassThru

    foreach ($file in @($stdout, $stderr)) {
        if (Test-Path -LiteralPath $file) {
            Get-Content -LiteralPath $file | ForEach-Object { Write-Host $_ }
        }
    }
    return $process.ExitCode
}

function Invoke-AsLocalService {
    # PostgreSQL documents that the cluster must be created by the account that will run the server.
    # The installer is elevated, so initdb is run by a one-shot scheduled task as
    # NT AUTHORITY\LocalService instead of as the administrator. Returns the exit code, or $null when
    # a task could not be created at all.
    param(
        [Parameter(Mandatory = $true)][string]$CommandFile,
        [Parameter(Mandatory = $true)][string]$ExitFile,
        [int]$TimeoutSeconds = 180
    )

    $taskName = 'PulseMonitorInitCluster'
    try {
        $action = New-ScheduledTaskAction -Execute $env:ComSpec -Argument "/c `"$CommandFile`"" -WorkingDirectory $DataRoot
        $principal = New-ScheduledTaskPrincipal -UserId 'NT AUTHORITY\LocalService' -LogonType ServiceAccount -RunLevel Limited
        $settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
        Register-ScheduledTask -TaskName $taskName -Action $action -Principal $principal -Settings $settings -Force | Out-Null
    } catch {
        Write-Warning "could not create a LocalService task: $($_.Exception.Message)"
        return $null
    }

    try {
        Remove-Item -LiteralPath $ExitFile -Force -ErrorAction SilentlyContinue
        Start-ScheduledTask -TaskName $taskName
        for ($i = 0; $i -lt ($TimeoutSeconds * 2); $i++) {
            if (Test-Path -LiteralPath $ExitFile) {
                $raw = (Get-Content -LiteralPath $ExitFile -Raw).Trim()
                if ($raw -match '^-?\d+$') { return [int]$raw }
            }
            Start-Sleep -Milliseconds 500
        }
        return -1
    } finally {
        Stop-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
        Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
    }
}

function Get-DatabaseLogTail {
    # The WinSW wrapper writes the server's stdout and stderr; postgres.log is only written when
    # PostgreSQL's own logging collector is enabled. Reading all of them is what makes a failure
    # explainable instead of silent.
    param([int]$Lines = 15)
    $sources = @(
        (Join-Path $logDir 'PulseMonitorDatabase.out.log'),
        (Join-Path $logDir 'PulseMonitorDatabase.err.log'),
        (Join-Path $logDir 'PulseMonitorDatabase.wrapper.log'),
        $pgLog,
        (Join-Path $logDir 'initdb.log')
    )
    $parts = @()
    foreach ($source in $sources) {
        if (Test-Path -LiteralPath $source) {
            $parts += "--- $source"
            $parts += (Get-Content -LiteralPath $source -Tail $Lines)
        }
    }
    if ($parts.Count -eq 0) { return '(no database log was written)' }
    return ($parts -join [Environment]::NewLine)
}

function Migrate-LegacyData {
    $programData = $env:ProgramData
    if (-not $programData) {
        return
    }
    $defaultDataRoot = Join-Path $programData 'PulseMonitor'
    if (-not [string]::Equals(
            [System.IO.Path]::GetFullPath($DataRoot),
            [System.IO.Path]::GetFullPath($defaultDataRoot),
            [System.StringComparison]::OrdinalIgnoreCase)) {
        return
    }

    $legacyRoot = Join-Path $programData 'PingMonitor'
    $legacyPgData = Join-Path $legacyRoot 'pgdata'
    if (-not (Test-Path -LiteralPath (Join-Path $legacyPgData 'PG_VERSION'))) {
        return
    }
    if (Test-Path -LiteralPath $pgData) {
        throw "Both legacy and PulseMonitor PostgreSQL data directories exist. Setup will not choose or overwrite either: '$legacyPgData' and '$pgData'."
    }

    Write-Step 'migrating the PingMonitor database'
    Move-Item -LiteralPath $legacyPgData -Destination $pgData

    $legacyConfig = Join-Path $legacyRoot 'config'
    if (Test-Path -LiteralPath $legacyConfig) {
        New-Item -ItemType Directory -Path $configDir -Force | Out-Null
        foreach ($file in Get-ChildItem -LiteralPath $legacyConfig -File) {
            if ($file.Name -eq 'application-password.txt') {
                continue
            }
            $destination = Join-Path $configDir $file.Name
            if ($file.Name -eq 'postgres-superuser.txt') {
                Copy-Item -LiteralPath $file.FullName -Destination $destination -Force
            } elseif (-not (Test-Path -LiteralPath $destination)) {
                Copy-Item -LiteralPath $file.FullName -Destination $destination
            }
        }
    }
    Write-Host "The PostgreSQL cluster was moved to $pgData; legacy backups and logs remain in $legacyRoot."
}

try {
    Migrate-LegacyData

    Write-Step 'checking the machine'
    $initdb = Join-Path $BinDir 'initdb.exe'
    $psql = Join-Path $BinDir 'psql.exe'
    $pgIsReady = Join-Path $BinDir 'pg_isready.exe'
    $postgres = Join-Path $BinDir 'postgres.exe'
    # -BinDir is {app}\PostgreSQL\bin, so {app} is two levels up: the program files folder, not
    # ProgramData. The application and the WinSW wrapper both live there.
    $appRoot = Split-Path -Path (Split-Path -Path $BinDir -Parent) -Parent
    $applicationExe = Join-Path $appRoot 'PulseMonitor\PulseMonitor.exe'
    $winSwSource = Join-Path $appRoot 'PulseMonitorService.exe'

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

    Write-Step 'preparing the data folder'
    $confFile = Join-Path $pgData 'postgresql.conf'
    $Port = Resolve-Port -Preferred $Port -Conf $confFile
    Write-Host "database port: $Port"

    # The cluster must be owned by the account that runs the server. Grant LocalService access
    # before initdb, then create the cluster as LocalService (see Invoke-AsLocalService).
    Write-Step 'giving LocalService access'
    Grant-DataRoot

    $bootstrapDir = Join-Path $DataRoot 'bootstrap'
    New-Item -ItemType Directory -Path $bootstrapDir -Force | Out-Null
    $bootstrapPw = Join-Path $bootstrapDir 'superuser.txt'
    $bootstrapCmd = Join-Path $bootstrapDir 'init-cluster.cmd'
    $bootstrapExit = Join-Path $bootstrapDir 'init.exit'
    $initLog = Join-Path $logDir 'initdb.log'

    if (-not (Test-Path -LiteralPath (Join-Path $pgData 'PG_VERSION'))) {
        if (Test-Path -LiteralPath $pgData) {
            Write-Host 'removing a partial data directory from an earlier attempt'
            Remove-Item -LiteralPath $pgData -Recurse -Force -ErrorAction SilentlyContinue
        }

        $superuserPassword = New-Secret
        Set-Content -LiteralPath $bootstrapPw -Value $superuserPassword -NoNewline -Encoding ascii

        $initdbLine = '"{0}" -D "{1}" -U postgres --auth-local=scram-sha-256 --auth-host=scram-sha-256 --pwfile="{2}" -E UTF8 --locale=C > "{3}" 2>&1' -f `
            $initdb, $pgData, $bootstrapPw, $initLog
        $taskTemp = Join-Path $bootstrapDir 'tmp'
        New-Item -ItemType Directory -Path $taskTemp -Force | Out-Null
        $bootstrapContent = @(
            '@echo off',
            ('set TEMP={0}' -f $taskTemp),
            ('set TMP={0}' -f $taskTemp),
            $initdbLine,
            'set RC=%ERRORLEVEL%',
            ('> "{0}" echo %RC%' -f $bootstrapExit)
        )
        Set-Content -LiteralPath $bootstrapCmd -Value $bootstrapContent -Encoding ascii

        Write-Host 'initialising the database as LocalService'
        $exitCode = Invoke-AsLocalService -CommandFile $bootstrapCmd -ExitFile $bootstrapExit
        if ($null -eq $exitCode) {
            # An edition or policy that cannot create the task: fall back to initdb as the
            # administrator, then hand the files to LocalService.
            Write-Warning 'initialising as the administrator instead, then giving the files to LocalService'
            & $initdb -D $pgData -U postgres --auth-local=scram-sha-256 --auth-host=scram-sha-256 "--pwfile=$bootstrapPw" -E UTF8 --locale=C *> $initLog
            $exitCode = $LASTEXITCODE
            if ($exitCode -eq 0) {
                & icacls.exe $pgData /setowner '*S-1-5-19' /T /C /Q | Out-Null
            }
        }

        if ($exitCode -ne 0) {
            $tail = if (Test-Path -LiteralPath $initLog) {
                (Get-Content -LiteralPath $initLog -Tail 20) -join [Environment]::NewLine
            } else { '(initdb wrote no log)' }
            Fail "initdb failed with exit code $exitCode.`n$tail"
        }

        Set-Content -LiteralPath $superuserFile -Value $superuserPassword -NoNewline -Encoding ascii
        Restrict-ToAdministrators -Path $superuserFile

        Add-Content -LiteralPath $confFile -Encoding utf8 -Value @"

# PulseMonitor: private instance, this machine only.
port = $Port
listen_addresses = '127.0.0.1'
"@
        Write-Host "configured port $Port on 127.0.0.1"
    } else {
        Write-Host 'the data directory already exists'

        # 1.0.x ran initdb as the administrator, so an older cluster is owned by an account that
        # does not run the server. Give it to LocalService; the access list is re-applied below.
        & icacls.exe $pgData /setowner '*S-1-5-19' /T /C /Q | Out-Null
        if ($LASTEXITCODE -ne 0) {
            Write-Warning "could not give $pgData to LocalService (exit $LASTEXITCODE)"
        }
        Grant-DataRoot

        $missing = @()
        if (-not (Select-String -LiteralPath $confFile -Pattern '^\s*port\s*=' -Quiet)) {
            $missing += "port = $Port"
        }
        if (-not (Select-String -LiteralPath $confFile -Pattern '^\s*listen_addresses\s*=' -Quiet)) {
            $missing += "listen_addresses = '127.0.0.1'"
        }
        if ($missing.Count -gt 0) {
            Add-Content -LiteralPath $confFile -Encoding utf8 -Value ("`n# PulseMonitor: repaired by a re-run.`n" + ($missing -join "`n"))
            Write-Host "repaired the configuration: $($missing -join ', ')"
        }
    }

    Remove-Item -LiteralPath $bootstrapPw, $bootstrapCmd, $bootstrapExit -Force -ErrorAction SilentlyContinue

    # The configuration folder holds the DPAPI blob and the superuser password file. Only the service
    # accounts and administrators may read it. No /T here: the superuser file keeps its tighter ACL.
    & icacls.exe $configDir /inheritance:r /grant '*S-1-5-32-544:(OI)(CI)F' /grant '*S-1-5-18:(OI)(CI)F' /grant '*S-1-5-19:(OI)(CI)M' | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "icacls could not restrict $configDir (exit $LASTEXITCODE)"
    }
    $dbConfig = Join-Path $configDir 'database.json'
    if (Test-Path -LiteralPath $dbConfig) {
        & icacls.exe $dbConfig /inheritance:r /grant '*S-1-5-32-544:F' /grant '*S-1-5-18:F' /grant '*S-1-5-19:R' | Out-Null
    }

    Write-Step "registering the $ServiceName service"
    # PostgreSQL 16 and later removed the built-in Windows service entry point ("runservice"), so
    # pg_ctl register and an sc.exe binPath both fail. The shipped WinSW wrapper hosts postgres.exe
    # instead, which also means the database runs as LocalService rather than with the installer's
    # administrative token -- postgres.exe refuses to start with one.
    if (-not (Test-Path -LiteralPath $winSwSource)) {
        Fail "the service wrapper was not found at $winSwSource"
    }
    $wrapperExe = Join-Path $appRoot 'PulseMonitorDatabase.exe'
    $wrapperXml = Join-Path $appRoot 'PulseMonitorDatabase.xml'
    Copy-Item -LiteralPath $winSwSource -Destination $wrapperExe -Force

    $xml = @"
<service>
  <id>$ServiceName</id>
  <name>PulseMonitor Database</name>
  <description>The private PostgreSQL instance used by PulseMonitor.</description>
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
    $startName = (Get-CimInstance Win32_Service -Filter "Name='$ServiceName'").StartName
    $startSid = $null
    try { $startSid = (New-Object System.Security.Principal.NTAccount($startName)).Translate([System.Security.Principal.SecurityIdentifier]).Value } catch { }
    if ($startSid -ne 'S-1-5-19') {
        Fail "the database service is not running as LocalService (start name: $startName). sc qc says:`n$query"
    }
    & sc.exe config $ServiceName start= auto | Out-Null
    & sc.exe failure $ServiceName reset= 86400 actions= restart/60000/restart/60000// | Out-Null
    & sc.exe description $ServiceName 'The private PostgreSQL instance used by PulseMonitor.' | Out-Null

    Write-Step 'starting the database'
    & $wrapperExe start 2>$null | Out-Null
    & sc.exe start $ServiceName 2>$null | Out-Null
    if (-not (Wait-Ready -PgIsReady $pgIsReady)) {
        Fail "the database did not accept connections within 30 seconds. Its log says:`n$(Get-DatabaseLogTail)"
    }
    Write-Host "the database is accepting connections on 127.0.0.1:$Port"

    Write-Step 'creating the role and database'
    if (-not (Test-Path -LiteralPath $superuserFile)) {
        Fail "the superuser password file $superuserFile is missing, so the application role cannot be created. Restore it from a backup, or remove $pgData and install again (this deletes monitoring history)."
    }
    $superuserPassword = (Get-Content -LiteralPath $superuserFile -Raw).Trim()
    # Generated in memory only: the DPAPI-protected connection string is the one copy that is kept.
    $applicationPassword = New-Secret -Length 40

    $env:PGPASSWORD = $superuserPassword
    try {
        Write-Host "role and database: $ApplicationName"
        $roleExists = & $psql -h 127.0.0.1 -p $Port -U postgres -d postgres -tAc "select 1 from pg_roles where rolname = '$ApplicationName'"
        if ($LASTEXITCODE -ne 0) { Fail "the database could not be reached as postgres (exit code $LASTEXITCODE)" }

        if ($roleExists -ne '1') {
            & $psql -h 127.0.0.1 -p $Port -U postgres -d postgres -v ON_ERROR_STOP=1 -c "CREATE ROLE $ApplicationName LOGIN PASSWORD '$applicationPassword';" 2>&1 | ForEach-Object { Write-Host $_ }
            if ($LASTEXITCODE -ne 0) { Fail "creating the role failed with exit code $LASTEXITCODE" }
        } else {
            # Keeps the role in step with the password the stored connection string uses, which is
            # what makes a re-run of this script repair an interrupted install.
            & $psql -h 127.0.0.1 -p $Port -U postgres -d postgres -v ON_ERROR_STOP=1 -c "ALTER ROLE $ApplicationName PASSWORD '$applicationPassword';" 2>&1 | ForEach-Object { Write-Host $_ }
            if ($LASTEXITCODE -ne 0) { Fail "updating the role password failed with exit code $LASTEXITCODE" }
            Write-Host 'the role already existed and its password was set'
        }

        # A separate call, deliberately: psql wraps one -c string in a single transaction, and
        # CREATE DATABASE cannot run inside a transaction.
        $databaseExists = & $psql -h 127.0.0.1 -p $Port -U postgres -d postgres -tAc "select 1 from pg_database where datname = '$ApplicationName'"
        if ($databaseExists -ne '1') {
            & $psql -h 127.0.0.1 -p $Port -U postgres -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE $ApplicationName OWNER $ApplicationName;" 2>&1 | ForEach-Object { Write-Host $_ }
            if ($LASTEXITCODE -ne 0) { Fail "creating the database failed with exit code $LASTEXITCODE" }
        } else {
            Write-Host 'the database already exists'
        }

        # Confirm the names actually exist before the connection string is written. A typo or an
        # unset variable here is otherwise only visible later as "password authentication failed".
        $roleCheck = (& $psql -h 127.0.0.1 -p $Port -U postgres -d postgres -tAc "select 1 from pg_roles where rolname = '$ApplicationName'").Trim()
        $dbCheck = (& $psql -h 127.0.0.1 -p $Port -U postgres -d postgres -tAc "select 1 from pg_database where datname = '$ApplicationName'").Trim()
        if ($roleCheck -ne '1' -or $dbCheck -ne '1') {
            Fail "the role or database was not created (role=$roleCheck database=$dbCheck)"
        }
        Write-Host "role and database are ready: $ApplicationName"
    } finally {
        Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    }

    Write-Step 'storing the protected connection string'
    $urlFile = Join-Path $env:TEMP ("pingmonitor-url-{0}.txt" -f ([guid]::NewGuid().ToString('N')))
    try {
        $url = "postgresql+asyncpg://${ApplicationName}:${applicationPassword}@127.0.0.1:${Port}/${ApplicationName}"
        Set-Content -LiteralPath $urlFile -Value $url -NoNewline -Encoding ascii
        $storeExit = Invoke-Application -Arguments ('--store-database-url --url-file "' + $urlFile + '"') -LogName 'store-database-url.log'
        if ($storeExit -ne 0) {
            Fail "storing the connection string failed with exit code $storeExit"
        }
    } finally {
        Remove-Item -LiteralPath $urlFile -Force -ErrorAction SilentlyContinue
    }

    Write-Step 'applying the database schema'
    $migrateExit = Invoke-Application -Arguments '--migrate' -LogName 'migrate.log'
    if ($migrateExit -ne 0) {
        $migrateLog = Join-Path $logDir 'migrate.log'
        $tail = if (Test-Path -LiteralPath $migrateLog) {
            (Get-Content -LiteralPath $migrateLog -Tail 15) -join [Environment]::NewLine
        } else { '(no migration log was written)' }
        Fail "the migration failed with exit code $migrateExit.`n$tail"
    }

    Write-Step 'giving the service account access to the finished files'
    # database.json is created after the folder restriction, and a file copied in by a later step may
    # not inherit the folder's entry. Apply the grant once more now that every file exists, before the
    # application service (running as LocalService) tries to read it.
    & icacls.exe $DataRoot /grant '*S-1-5-19:(OI)(CI)M' /T /Q | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Fail "icacls could not give LocalService access to the finished files (exit $LASTEXITCODE)."
    }
    & icacls.exe $configDir /grant '*S-1-5-19:(OI)(CI)M' /T /Q | Out-Null

    Write-Host ''
    Write-Host "Database ready on 127.0.0.1:$Port as the $ServiceName service."
    Write-Host "Log: $logFile"
    exit 0
} catch {
    Fail "$($_.Exception.Message)"
} finally {
    if ($transcript) { try { Stop-Transcript | Out-Null } catch { } }
}
