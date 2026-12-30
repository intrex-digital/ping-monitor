# PulseMonitor 2.0.14

Published: 2026-12-30

## Improved

- Add search and category filtering to the mobile Network Tools switcher.
- Add links between Network Tools and Network Utilities for easier discovery.
- Update the documented integrated network tool count and list the What is my IP and IP blacklist tools.

## Verification

- Frontend: all tests, lint, type-check and production build passed.
- Backend: pytest and Ruff lint passed.
- Backend suite passed; tests requiring PostgreSQL or live network access were skipped in this local
  environment.
- Backend Ruff lint passed. Repository-wide Ruff formatting reports 26 existing unformatted files;
  strict mypy reports 81 existing errors across 21 files. Recent CI runs on the prior `main` commit
  fail on these repository-wide baseline checks.
- Windows installer compiled successfully (92,492,492 bytes); the packaged executable reports
  version 2.0.14. The build retained the bundled IEEE OUI data because TLS verification blocked its
  refresh.
- Installer SHA-256: `39C0493F17D42E6A803AA9C0DDA30C02C95CACD84F82E68D58190AA66AD26C72`.
- A clean-VM install/upgrade check was not performed.
