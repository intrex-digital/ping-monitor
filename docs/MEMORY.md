# Project Memory

The current state of PingMonitor. Update it at the end of every task. Permanent decisions belong in `docs/DECISIONS.md`.

**Last updated:** 11 Dec 2026

## Current Status

Phase 1 (Setup) is complete. The backend serves a health endpoint with all checks passing, and the
frontend builds, lints, type checks and tests. The design tokens and base components exist but no
screen uses them yet.

## Completed

- PRD.md, ARCHITECTURE.md, DESIGN.md, DECISIONS.md, RULES.md, TASKS.md
- **TASK-001** Repository layout, `.gitignore`, `.gitattributes`, `.editorconfig`, README
- **TASK-002** FastAPI backend, health endpoint, pytest, ruff and mypy (strict) all passing
- **TASK-003** React, TypeScript, Vite, Tailwind CSS, ESLint, Prettier and Vitest
- **TASK-004** Design tokens, bundled Inter, and the Button, Input, Card, Badge, Dialog and Table
  components with tests

## Current Task

None in progress. Next: **TASK-005** (ping one host through the Windows ICMP API).

## Development Notes

- Use the 64-bit Python 3.12 interpreter. The `py` launcher defaults to a 32-bit 3.15, which the
  project does not support.
- Backend dependencies are pinned in `requirements.txt` and `requirements-dev.txt`. They are pinned
  exactly because the package index now carries versions that need a newer Python and unpinned
  resolution backtracks for a long time.
- Run `npm` as `npm.cmd` on a machine whose PowerShell execution policy is `Restricted`; the
  `npm.ps1` shim cannot load.
- Vitest uses the `threads` pool instead of forked child processes.
- PostgreSQL is not installed on the development machine yet. TASK-008 covers it, on port 15432 as
  ARCHITECTURE.md specifies.

## Waiting for Approval

- ADR-003 to ADR-011 are `Proposed`, not yet accepted.
- Assumed values in the PRD: 500 hosts, 5-second interval, Down after 3 failures, retention periods, one administrator, supported Windows versions.
- The Warning status in DESIGN.md is not in the PRD.

## Open Questions

- Is a browser-based interface acceptable as "desktop software" (ADR-003)?
- Is HTTP acceptable for version 1 (ADR-010)?
- Should the Warning state in DESIGN.md be added to the PRD?
- Are alerts needed in version 1? They are currently out of scope.

## Known Issues

- No code exercises the monitor engine yet, so nothing has been measured against the 500-host
  target.
- PostgreSQL is not installed, so the database layer is untested.

## Risks to Check Early

- 500 hosts pinged within the 5-second interval (TASK-006).
- ICMP working from a service running as `LocalService` after reboot (TASK-007).

## Next Step

Resolve the open questions, then start TASK-005. TASK-005 to TASK-007 prove the risky parts before
any database work begins.
