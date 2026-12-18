# PingMonitor

A compact Windows application that monitors many hosts at once with ICMP ping and shows the
results in a web dashboard. It installs with its own database and runs in the background as a
Windows service, so monitoring continues when nobody is signed in.

Version 1 targets **Windows** only.

## Install it

Download **`PingMonitor-Setup.exe`** from the [latest release](../../releases/latest) and run it as
administrator. It installs everything it needs â€” the dashboard, the monitor service and a private
PostgreSQL â€” and asks only for the address to listen on, the port and an administrator password.

When it finishes, the dashboard is at `https://localhost:59698/` and monitoring runs as a Windows
service, so it continues with nobody signed in and after a reboot.

What the first screens look like, what the installer does, and the known limitations are in
[docs/RELEASE-NOTES-1.9.4.md](docs/RELEASE-NOTES-1.9.4.md). To use the product, read
[docs/USER-GUIDE.md](docs/USER-GUIDE.md). To build the installer yourself, see
[docs/RELEASING.md](docs/RELEASING.md).

## Documents

Read these before writing code. `RULES.md` applies to everyone, human or AI.

| File | Answers |
|---|---|
| [docs/PRD.md](docs/PRD.md) | What we are building and why |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | How it works |
| [docs/DESIGN.md](docs/DESIGN.md) | How it looks and feels |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Why technical choices were made |
| [docs/PATH-DIAGNOSTICS.md](docs/PATH-DIAGNOSTICS.md) | MTR/PMTUD/TCP path diagnostics design and safety limits (documentation gate) |
| [docs/INCIDENT-LIFECYCLE.md](docs/INCIDENT-LIFECYCLE.md) | Canonical incident dedup, escalation and notification outbox (documentation gate) |
| [docs/PROBE-TELEMETRY-AND-ALERTING.md](docs/PROBE-TELEMETRY-AND-ALERTING.md) | Version 2 probe/rollup/alert design (schema, probes, ingestion, alerts, APIs and maintenance tooling landed; 24h soak/cutover pending) |
| [docs/RULES.md](docs/RULES.md) | How code is written here |
| [docs/TASKS.md](docs/TASKS.md) | The work, in dependency order |
| [docs/MEMORY.md](docs/MEMORY.md) | Current state of the project |
| [docs/USER-GUIDE.md](docs/USER-GUIDE.md) | How to use the installed product |
| [docs/GAP-ANALYSIS.md](docs/GAP-ANALYSIS.md) | What was missing before 1.1.0, and what closed it |

## Stack

Python 3.12 with FastAPI and Uvicorn, React with TypeScript and Vite, Tailwind CSS, PostgreSQL,
and the Windows ICMP API through `ctypes`. Full stack and rationale: `docs/ARCHITECTURE.md` and
`docs/DECISIONS.md`.

## Requirements for development

| Tool | Version | Notes |
|---|---|---|
| Python | 3.12 (64-bit) | The `py` launcher also lists a 32-bit 3.15; use the 64-bit 3.12 interpreter explicitly |
| Node.js | 22 or later | Node.js is needed to build the UI only |
| npm | 11 or later | Ships with Node.js |
| PostgreSQL | 17 | Development runs a portable instance on `127.0.0.1:15432`; the installed product uses a bundled service |

## Layout

```
backend/
  app/
    api/            # routes and WebSocket
    services/       # business logic
    repositories/   # database queries
    monitor/        # scheduler, state tracker, writer
    network/        # ICMP, traceroute, DNS
    models/         # database models
    schemas/        # request and response types
    core/           # config, security, logging
    main.py
  migrations/       # Alembic
  tests/
frontend/
  src/
    app/            # routing and providers
    components/     # reusable UI
    features/       # auth, dashboard, hosts, import, logs, tools
    services/       # API and WebSocket clients
    lib/
    types/
    utils/
installer/          # Inno Setup, service definitions, scripts
docs/
```

## Development setup

### Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Run the checks:

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m mypy .
```

Run the API locally:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

### The administrator account

The dashboard is behind a login. Create the account, or reset its password, from the backend folder:

```powershell
.\.venv\Scripts\python.exe -m scripts.create_admin
```

There is one account, named `admin`, and the login form asks only for the password. Everything under
`/api` needs a session except signing in.

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

Run the checks:

```powershell
npm run lint
npm run typecheck
npm run test
npm run build
```

### Database

Development uses a portable PostgreSQL 17 in `%LOCALAPPDATA%\PingMonitorDev`, listening on
`127.0.0.1:15432`, so nothing has to be installed as a Windows service. Start and stop it with:

```powershell
$dev = Join-Path $env:LOCALAPPDATA 'PingMonitorDev'
& "$dev\pgsql\bin\pg_ctl.exe" -D "$dev\pgdata" -l "$dev\postgres.log" -o '-p 15432 -c listen_addresses=127.0.0.1' start
& "$dev\pgsql\bin\pg_ctl.exe" -D "$dev\pgdata" stop
```

The development role, password and database are all `pingmonitor`, on loopback only. Point the
application somewhere else with `PINGMONITOR_DATABASE_URL`:

```powershell
$env:PINGMONITOR_DATABASE_URL = 'postgresql+asyncpg://user:password@host:5432/database'
```

Migrations live in `backend/migrations` and are the only way the schema changes:

```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic check
```

The tests marked `integration` use a separate database, `pingmonitor_test`, and run the real
migrations against it. Override it with `PINGMONITOR_TEST_DATABASE_URL`; when no database is
reachable those tests skip instead of failing.

### Network layer checks

```powershell
cd backend
python -m scripts.ping 127.0.0.1 8.8.8.8 --timeout 1000
python -m scripts.benchmark_ping --hosts 500 --workers 256 --timeout 1000
```

`scripts.ping` is the quickest way to confirm a machine is allowed to send ICMP at all.
Unit tests never send packets; the tests that do are marked and run with `pytest -m live`.

## Windows services

The supported installation path is the installer. Under it, the application is the packaged app
wrapped by WinSW so Windows can run it as `LocalService` with nobody signed in. The database is a
second WinSW service running the bundled PostgreSQL as the same account, and the application service
depends on it.

The scripts the installer calls can also be run by hand, in this order, from an elevated shell:

```powershell
Set-ExecutionPolicy -Scope Process Bypass

# 1. Build the application folder (no administrator needed)
.\installer\scripts\build-app.ps1

# 2. Copy it to Program Files and create the database (administrator)
.\installer\scripts\init-database.ps1 -BinDir "$env:ProgramFiles\PingMonitor\PostgreSQL\bin"

# 3. Register and start the service (administrator)
.\installer\scripts\install-service.ps1 -Port 59698 -HostAddress 127.0.0.1

# 4. Check both services and the readiness probe
Get-Service PingMonitor, PingMonitorDatabase
Invoke-RestMethod http://127.0.0.1:59698/healthz
Get-Content "$env:ProgramData\PingMonitor\logs\service.log" -Tail 20

# 5. Remove them
.\installer\scripts\uninstall-service.ps1
```

`/healthz` answers only from the machine itself and reports whether the database and the engine are
up. It is what `install-service.ps1` waits for before it reports success.

`get-winsw.ps1` downloads the service wrapper on demand; the download is pinned to WinSW 2.14.2 by
version and SHA256.

## Continuous integration

`.github/workflows/ci.yml` runs on every push and pull request:

- backend lint, types and the full test suite against PostgreSQL;
- frontend format, lint, types, tests and a production build;
- an end-to-end run of `backend/scripts/qa_smoke.py` against a started application;
- an advisory dependency audit (`pip-audit`, `npm audit`).

## Workflow

Work one task at a time from `docs/TASKS.md`, directly on `main`, and commit with the task ID:

```
Pick the next task -> Implement -> Test -> Review -> Mark complete -> Next task
```

Update `docs/MEMORY.md` when a task finishes.
