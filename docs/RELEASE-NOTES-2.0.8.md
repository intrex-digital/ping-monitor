# PulseMonitor 2.0.8

Published: 2026-12-29

## Added

- **ISP IPAM manager**: Track upstream/APNIC blocks, customer records, prefix assignments, optional
  gateway targets, lease dates, and recipient history.
- **IPv4/IPv6 prefix operations**: Allocate aligned free subnets, split a block, merge eligible
  siblings, resize a prefix, and generate route summaries.
- **Import and recovery**: Stage bounded CSV, TSV, XLS, XLSX, and ODS imports for review before
  commit; retain batch history and permit guarded undo.
- **Operational reporting**: Search recorded IPs, inspect allocation history, review block
  utilization and expiry, and export block/customer/provider reports to CSV or PDF.
- Added the ISP IPAM operator guide, architecture reference, in-app English/Bangla coverage, and
  five workflow screenshots.

## Improved

- Preserve retired prefixes and released address records as historical records.
- Keep prefixes in configurable quarantine after assignment release and protect active child,
  assignment, and address records from unsafe retirement.
- Make subnet allocation avoid directly recorded host addresses and accurately account for explicit
  allocated, DHCP, and reserved host entries in utilization.
- Keep IANA special-purpose ranges reference-only; capture actual upstream source/provider
  provenance separately.

## Verification

- Backend IPAM tests: 24 passed; all 3 PostgreSQL integration tests passed against a disposable
  PostgreSQL 17 database with the full migration chain applied.
- Full backend run: 765 passed; 4 unrelated legacy integration tests failed (backfill counts, the
  0002 sample fixture, host address uniqueness, and target listing).
- Ruff and targeted mypy passed. Frontend typecheck, lint, production build, and all 97 tests passed.
- Alembic upgrade and downgrade SQL rendered offline; migration 0021 was also applied to the
  disposable PostgreSQL database.
- The 88.6 MB Windows installer builds successfully and reports version 2.0.8. It is unsigned.

## Release artifact

Download `PulseMonitor-Setup.exe` and verify its SHA-256 digest before running it:

`C66CDA5341F39A54B7FC8774631F80B5F56E3E5FFD993521299BD862C7DD12C8`
