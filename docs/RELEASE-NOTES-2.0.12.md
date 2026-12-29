# PulseMonitor 2.0.12

Published: 2026-12-30

## Added

- Move IPAM, subnet discovery, Wake-on-LAN, and mail health tools to a dedicated Network Utilities page.
- Add site diagram and tree views to Groups & sites and the Public Status page.
- Show group membership and device status in the selected site's hierarchy.
- Limit public hierarchy data to site/group names, target names, memberships, and status; target
  addresses and configuration remain private.

## Improved

- Keep Groups & sites focused on site and group management, with a consistent site selector and view switcher.

## Verification

- Frontend formatting, lint, type-check, production build, and all 111 tests passed.
- The backend suite against temporary PostgreSQL 17.9 completed with 777 passed, 4 failed, and 3
  deselected. Remaining failures are in backfill idempotency, migration 0002, host uniqueness, and
  target filtering tests. The changed public-status tests passed.
- Backend `ruff check` and focused checks for the changed tests passed. Repository-wide Ruff
  formatting reports 27 unformatted files, and mypy reports 81 errors across 21 files.
- The Windows installer compiled; its packaged executable reports version `2.0.12`. A clean-VM
  install/upgrade check was not performed.
- The build could not refresh the IEEE OUI registry because TLS certificate verification failed;
  it retained the bundled registry.
- Installer SHA-256: `3550E36884E628746792FCFD4499057B8F2FF13A7DE0C281680C0FC4D778F778`.
- A clean-VM install/upgrade check was not performed.
