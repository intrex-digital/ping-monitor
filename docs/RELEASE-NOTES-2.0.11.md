# PulseMonitor 2.0.11

Published: 2026-12-30

## Added

- Add direct Edit and Manage actions for groups and sites.
- Assign and remove targets in groups, then assign or move groups between sites.
- View a selected site's groups and monitored device status in a hierarchy diagram.

## Improved

- Remove the separate bulk target actions and replace the targets table with the site diagram.
- Persist each group's site assignment and enforce site-scoped access to the new relationships.
- Add database migration `0022_groups_belong_to_sites`.

## Verification

- Frontend formatting, lint, type-check, 29 test files (106 tests), and production build passed.
- The inventory API and site-access tests passed against an isolated PostgreSQL database (3 tests).
- The full backend suite still has four failures in existing PostgreSQL integration tests. Repository-wide
  Ruff formatting and mypy checks also have existing failures; GitHub CI is not green.
- The Windows installer compiled and its packaged executable reports version `2.0.11`. A clean-VM
  install/upgrade check was not performed.
- Installer SHA-256: `4E276B3DCC08EF3A88C701BDE46AA19D91D54DFD149D509B74C82CE67F2FBB9F`.
