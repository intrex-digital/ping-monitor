# PulseMonitor 2.0.7

Published: 2026-12-29

## Added

- **ISP IPAM lease tracking**: Record customer names and allocation/expiry dates on managed
  prefixes, newly allocated subnets, and individual address assignments.
- **Lease and utilization monitoring**: Review prefix/address expiry alerts and subnet/address
  utilization; configure warning windows and utilization thresholds in the IPAM workspace.
- **Durable IPAM change history**: View actor-attributed before/after snapshots for prefix, subnet,
  address-record, and monitoring-setting changes.

## Improved

- IANA special-purpose data remains a read-only reference and can no longer be selected as the
  source for new managed allocations.
- Expanded the IPAM operator guide and design with ISP allocation, monitoring, and audit details.

## Verification

- Backend: 632 passed, 123 skipped.
- Frontend: 97 passed; typecheck, lint, and production build passed.
- Alembic migration chain rendered successfully in offline SQL mode. A live database migration was
  not run in this environment.

## Release artifact

Download `PulseMonitor-Setup.exe` and verify its SHA-256 digest before running it:

`DC951BB2FD59EE7D84501498A13CAC93CEC8F4A2D17D2F098675BDB4CE9EEE94`
