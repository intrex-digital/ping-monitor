# PingMonitor

A compact Windows application that monitors many hosts at once with ICMP ping and shows the
results in a web dashboard. It installs with its own database and runs in the background as a
Windows service, so monitoring continues when nobody is signed in.

Version 1 targets **Windows** only.

## Documents

Read these before writing code. `RULES.md` applies to everyone, human or AI.

| File | Answers |
|---|---|
| [docs/PRD.md](docs/PRD.md) | What we are building and why |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | How it works |
| [docs/DESIGN.md](docs/DESIGN.md) | How it looks and feels |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Why technical choices were made |
| [docs/RULES.md](docs/RULES.md) | How code is written here |
| [docs/TASKS.md](docs/TASKS.md) | The work, in dependency order |
| [docs/MEMORY.md](docs/MEMORY.md) | Current state of the project |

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
| PostgreSQL | 17 | Needed from TASK-008 onwards; runs on port 15432 |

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

## Workflow

Work one task at a time from `docs/TASKS.md`, directly on `main`, and commit with the task ID:

```
Pick the next task -> Implement -> Test -> Review -> Mark complete -> Next task
```

Update `docs/MEMORY.md` when a task finishes.
