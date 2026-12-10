# Project Memory

The current state of PingMonitor. Update it at the end of every task. Permanent decisions belong in `docs/DECISIONS.md`.

**Last updated:** 10 Dec 2026

## Current Status

Planning documents are drafted. No code has been written.

## Completed

- PRD.md
- ARCHITECTURE.md
- DESIGN.md
- DECISIONS.md
- RULES.md
- TASKS.md

## Current Task

None in progress. Next: **TASK-001** (Git, folder structure and documents).

## Waiting for Approval

- ADR-003 to ADR-011 are `Proposed`, not yet accepted.
- Assumed values in the PRD: 500 hosts, 5-second interval, Down after 3 failures, retention periods, one administrator, supported Windows versions.

## Open Questions

- Is a browser-based interface acceptable as "desktop software" (ADR-003)?
- Is HTTP acceptable for version 1 (ADR-010)?
- Should the Warning state in DESIGN.md be added to the PRD?
- Are alerts needed in version 1? They are currently out of scope.

## Known Issues

None yet, as there is no code.

## Risks to Check Early

- 500 hosts pinged within the 5-second interval (TASK-006).
- ICMP working from a service running as `LocalService` after reboot (TASK-007).

## Next Step

Review the open questions, then start TASK-001.
