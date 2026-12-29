# PulseMonitor 2.0.9

Published: 2026-12-29

## Added

- Add context-aware links between monitored hosts, targets, IPAM addresses, and network tools.
- Prefill tool inputs from deep links, including TCP target ports for port scans.
- Add result pivots from ping and path diagnostics to IP lookup.

## Improved

- Connect IPAM address records and address searches to IP lookup and ping.
- Carry the selected asset into the related tool workflow to reduce repeated entry.

## Verification

- Frontend formatting, lint, type-check, production build, and all 97 tests passed.
- Backend Ruff lint and the full test suite passed. Repository-wide mypy and formatting checks
  still report existing findings outside this change.
- Windows installer built with PostgreSQL 17.9; the packaged executable reports version 2.0.9.
- The installer is unsigned.

## Release artifact

Download `PulseMonitor-Setup.exe` and verify its SHA-256 digest before running it:

`6D297D8535BFB65B513DB63F4219FC45E25E608DC2E48EB59BF4E57DD1CD4200`
