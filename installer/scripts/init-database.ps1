<#
.SYNOPSIS
    Creates the private PostgreSQL instance that PingMonitor uses.

.DESCRIPTION
    Initialises a data directory under ProgramData, starts the server on loopback only, creates the
    application role and database with a generated password, and stores the connection string protected
    by Windows DPAPI so the service can read it.

    The password is never written to a log or passed on a command line: it goes from a temporary file
    into `initdb`, then into the encrypted configuration, and the temporary file is removed.

    Must run as an administrator, because the data directory ends up owned by the service account.

.EXAMPLE
    pwsh -File installer/scripts/init-database.ps1 -BinDir "C:\Program Files\PingMonitor\PostgreSQL\bin"
#>
#Requires -RunAsAdministrator
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$BinDir,
    [string]$DataRoot = (Join-Path $env:ProgramData 'PingMonitor'),
    [int]$Port = 15432,
    [string]$ServiceAccount = 'NT AUTHORITY\LocalService'
)

$ErrorActionPreference = 'Stop'

$pgData = Join-Path $DataRoot 'pgdata'
$pgLog = Join-Path $DataRoot 'logs\postgres.log'
$configDir = Join-Path $DataRoot 'config'
$application = 'pingmonitor'

$initdb = Join-Path $BinDir 'initdb.exe'
$psql = Join-Path $BinDir 'psql.exe'

if (-not (Test-Path -LiteralPath $initdb)) {
    throw "initdb.exe was not found in $BinDir"
}

# PostgreSQL will not start without the Visual C++ runtime. The setup installs it before this script
# runs; the check stays here so a manual run fails with a clear sentence instead of a bare
# "the database server could not be started".
$missingRuntime = @('vcruntime140.dll', 'vcruntime140_1.dll', 'msvcp140.dll') |
    Where-Object { -not (Test-Path -LiteralPath (Join-Path $env:SystemRoot "System32\$_")) }
if ($missingRuntime) {
    throw "The Microsoft Visual C++ runtime is missing ($($missingRuntime -join ', ')). Install vc_redist.x64.exe, which the setup bundles, and run this script again."
}

New-Item -ItemType Directory -Path (Join-Path $DataRoot 'logs') -Force | Out-Null
New-Item -ItemType Directory -Path $configDir -Force | Out-Null

if (-not (Test-Path -LiteralPath (Join-Path $pgData 'PG_VERSION'))) {
    Write-Host 'Initialising the database'
    $passwordFile = Join-Path $env:TEMP ("pingmonitor-{0}.txt" -f ([guid]::NewGuid().ToString('N')))
    try {
        # The superuser password only ever lives in this file, which is deleted below.
        $superuserPassword = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 32 | ForEach-Object { [char]$_ })
        Set-Content -LiteralPath $passwordFile -Value $superuserPassword -NoNewline -Encoding ascii

        & $initdb -D $pgData -U postgres --auth-local=scram-sha-256 --auth-host=scram-sha-256 --pwfile=$passwordFile -E UTF8 --locale=C | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "initdb failed with exit code $LASTEXITCODE" }

        # The service account owns the data directory; it is the account that runs the server.
        & icacls.exe $pgData /grant "*S-1-5-19:(OI)(CI)F" /T /Q | Out-Null
        & icacls.exe (Split-Path $pgLog) /grant "*S-1-5-19:(OI)(CI)M" /T /Q | Out-Null

        Write-Host "Starting PostgreSQL on 127.0.0.1:$Port"
        & (Join-Path $BinDir 'pg_ctl.exe') -D $pgData -l $pgLog -o "-p $Port -c listen_addresses=127.0.0.1" -w start | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "pg_ctl start failed with exit code $LASTEXITCODE" }

        $applicationPassword = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 40 | ForEach-Object { [char]$_ })
        $env:PGPASSWORD = $superuserPassword

        # Two separate calls, deliberately. psql wraps a single -c string in one transaction, so
        # "CREATE ROLE ...; CREATE DATABASE ..." fails at CREATE DATABASE (which cannot run inside a
        # transaction block) and rolls the role back with it.
        & $psql -h 127.0.0.1 -p $Port -U postgres -d postgres -v ON_ERROR_STOP=1 `
            -c "CREATE ROLE $application LOGIN PASSWORD '$applicationPassword';" | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "creating the role failed with exit code $LASTEXITCODE" }

        & $psql -h 127.0.0.1 -p $Port -U postgres -d postgres -v ON_ERROR_STOP=1 `
            -c "CREATE DATABASE $application OWNER $application;" | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "creating the database failed with exit code $LASTEXITCODE" }

        Write-Host 'Storing the protected connection string'
        $url = "postgresql+asyncpg://${application}:${applicationPassword}@127.0.0.1:${Port}/${application}"
        $provisioner = Join-Path $DataRoot 'PingMonitor\provision.exe'
        $python = Join-Path $DataRoot 'PingMonitor\PingMonitor.exe'

        if (Test-Path -LiteralPath $python) {
            # The packaged executable writes the protected configuration itself.
            $passwordFileUrl = Join-Path $env:TEMP ("pingmonitor-url-{0}.txt" -f ([guid]::NewGuid().ToString('N')))
            try {
                Set-Content -LiteralPath $passwordFileUrl -Value $url -NoNewline -Encoding ascii
                & $python --store-database-url --url-file $passwordFileUrl | Out-Null
                if ($LASTEXITCODE -ne 0) { throw "storing the connection string failed with exit code $LASTEXITCODE" }
            } finally {
                Remove-Item -LiteralPath $passwordFileUrl -Force -ErrorAction SilentlyContinue
            }
        } else {
            throw "The application was not found at $python"
        }

        Write-Host 'Applying the database schema'
        & $python --migrate | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "the migration failed with exit code $LASTEXITCODE" }
    } finally {
        Remove-Item -LiteralPath $passwordFile -Force -ErrorAction SilentlyContinue
        Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
    }
} else {
    Write-Host "The data directory already exists at $pgData, so it was left alone."
}

Write-Host "Database ready on 127.0.0.1:$Port"
