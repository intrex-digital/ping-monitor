# PulseMonitor 2.0.15

Published: 2026-12-30

## Fixed

- Fix HTTP 500 when loading IP reservations by allowing the response schema to read SQLAlchemy ORM
  attributes.

## Verification

- Backend regression test, full suite, and Ruff lint passed. PostgreSQL-dependent and live-network
  tests were skipped locally.
- Repository-wide Ruff formatting reports 26 existing unformatted files; strict mypy reports 81 existing errors across 21 files.
- The Windows installer built successfully; the packaged executable reports version 2.0.15.
- Installer size: 92,489,482 bytes. SHA-256:
  `6FBC12AEE07BE1B5BD977D8B9A67F184F82B4BFC36AFFB2580555DB21D636175`.
- The OUI registry refresh could not verify TLS, so the installer retains the bundled OUI data.
- A clean-VM install/upgrade check was not performed.
