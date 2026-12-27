<#
.SYNOPSIS
    Builds the release installer: PulseMonitor-Setup.exe.

.DESCRIPTION
    Runs the whole release chain in order:

      1. builds the web UI and packages the application (build-app.ps1),
      2. stages the PostgreSQL binaries the installer bundles (bin, lib and share only; the pgAdmin
         copy in an installed PostgreSQL is 690 MB and is not needed),
      3. compiles installer\PulseMonitor.iss with Inno Setup.

    Needs no administrator rights. Needs Inno Setup 6, either installed or extracted portably with
    `/PORTABLE=1`; pass -Iscc to point at ISCC.exe if it is somewhere unusual.

.EXAMPLE
    pwsh -File installer/scripts/build-installer.ps1 -PostgresDir "C:\Program Files\PostgreSQL\17"
#>
[CmdletBinding()]
param(
    [string]$Python = '',
    [string]$Iscc = (Join-Path $env:LOCALAPPDATA 'Programs\InnoSetup\ISCC.exe'),
    #: An installed PostgreSQL to take bin, lib and share from. The private development copy is the
    #: default so a first build works on a machine that followed README.md.
    [string]$PostgresDir = (Join-Path $env:LOCALAPPDATA 'PulseMonitorDev\pgsql'),
    [switch]$SkipApp
)

$ErrorActionPreference = 'Stop'

# $PSScriptRoot is empty while parameter defaults are bound in Windows PowerShell 5.1, so the
# interpreter path is filled in here instead of in the param block.
if (-not $Python) {
    $Python = Join-Path $PSScriptRoot '..\..\backend\.venv\Scripts\python.exe'
}

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$installerDir = Join-Path $repoRoot 'installer'
$staged = Join-Path $installerDir 'pgsql'
$output = Join-Path $installerDir 'output\PulseMonitor-Setup.exe'

# The Visual C++ runtime ships inside the setup, because PostgreSQL will not start without it and a
# clean machine often lacks it. It is 24 MB, so it is fetched once and ignored by git.
$redist = Join-Path $installerDir 'redist\vc_redist.x64.exe'
if (-not (Test-Path -LiteralPath $redist)) {
    Write-Host '=== 0. fetching the Visual C++ redistributable (24 MB) ==='
    New-Item -ItemType Directory -Path (Split-Path $redist) -Force | Out-Null
    $previous = [Net.ServicePointManager]::SecurityProtocol
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    try {
        Invoke-WebRequest -Uri 'https://aka.ms/vs/17/release/vc_redist.x64.exe' -OutFile $redist -UseBasicParsing -TimeoutSec 300
    } finally {
        [Net.ServicePointManager]::SecurityProtocol = $previous
    }
}

if (-not (Test-Path -LiteralPath $Iscc)) {
    $known = @(
        (Join-Path ${env:ProgramFiles} 'Inno Setup 6\ISCC.exe'),
        (Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe')
    ) | Where-Object { Test-Path -LiteralPath $_ }

    if ($known) {
        $Iscc = $known[0]
    } else {
        throw "ISCC.exe was not found. Install Inno Setup 6, or extract it portably with '/PORTABLE=1' and pass -Iscc."
    }
}

if (-not $SkipApp) {
    Write-Host '=== 1. building the application ==='
    & (Join-Path $PSScriptRoot 'build-app.ps1') -Python $Python
    if ($LASTEXITCODE -ne 0) { throw "The application build failed with exit code $LASTEXITCODE" }
}

Write-Host '=== 2a. checking every installer script parses ==='
# A missing variable name in a script is a runtime error at the worst possible moment. Parsing them
# here turns it into a build failure instead.
$parseFailed = $false
foreach ($script in Get-ChildItem -Path (Join-Path $installerDir 'scripts') -Filter *.ps1) {
    $tokens = $null
    $errors = $null
    $ast = [System.Management.Automation.Language.Parser]::ParseFile($script.FullName, [ref]$tokens, [ref]$errors)
    if ($errors.Count -gt 0) {
        $parseFailed = $true
        foreach ($parseError in $errors) {
            Write-Host "  $($script.Name): line $($parseError.Extent.StartLineNumber): $($parseError.Message)"
        }
    }

    # PowerShell parses a line such as ` = 'name'` as a *command* named `=`, so a missing variable
    # name is not a parse error. It fails at run time, which is how a broken uninstaller shipped.
    $badCommands = $ast.FindAll({
        param($node)
        $node -is [System.Management.Automation.Language.CommandAst] -and
            $node.GetCommandName() -match '^[=+\-*/%!&|]+$'
    }, $true)
    foreach ($bad in $badCommands) {
        $parseFailed = $true
        Write-Host "  $($script.Name): line $($bad.Extent.StartLineNumber): a statement starts with the operator '$($bad.GetCommandName())'"
    }
}
if ($parseFailed) { throw 'At least one installer script does not parse; fix it before building.' }
Write-Host 'All installer scripts parse.'

Write-Host '=== 2. staging PostgreSQL ==='
if (-not (Test-Path -LiteralPath (Join-Path $PostgresDir 'bin\initdb.exe'))) {
    throw "'$PostgresDir' does not look like a PostgreSQL installation (no bin\initdb.exe). Pass -PostgresDir."
}

if (Test-Path -LiteralPath $staged) { Remove-Item -LiteralPath $staged -Recurse -Force }
New-Item -ItemType Directory -Path $staged -Force | Out-Null

foreach ($folder in 'bin', 'lib', 'share') {
    Copy-Item (Join-Path $PostgresDir $folder) -Destination $staged -Recurse -Force
}
$stagedMb = [math]::Round((Get-ChildItem $staged -Recurse -File | Measure-Object Length -Sum).Sum / 1MB, 0)
Write-Host "Staged $stagedMb MB of PostgreSQL from $PostgresDir"

Write-Host '=== 3. compiling the installer ==='
$ErrorActionPreference = 'Continue'
& $Iscc (Join-Path $installerDir 'PulseMonitor.iss') 2>&1 | ForEach-Object { Write-Host $_ }
$isccExit = $LASTEXITCODE
$ErrorActionPreference = 'Stop'

if ($isccExit -ne 0) { throw "ISCC failed with exit code $isccExit" }
if (-not (Test-Path -LiteralPath $output)) { throw "ISCC reported success but produced no $output" }

$size = [math]::Round((Get-Item -LiteralPath $output).Length / 1MB, 1)
Write-Host ''
Write-Host ("Release build: {0} ({1} MB)" -f $output, $size)
Write-Host 'This is the file to attach to a GitHub release. It needs administrator rights to run.'
