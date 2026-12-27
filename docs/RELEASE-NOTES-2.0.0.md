# PulseMonitor 2.0.0

Published: 2026-12-27

## Highlights

- Rebranded the complete product, installer and Windows services as **PulseMonitor**.
- Added users, roles, site scopes, TOTP and LDAP/AD enterprise authentication.
- Added remote probes, topology, SNMP observability and syslog/trap correlation.
- Added configuration backup, server agents, scoped API tokens and Prometheus metrics.
- Added IPv6 target support, public-access controls, verified updates and encrypted database backup.
- Added route-level lazy loading and Playwright browser smoke coverage.

## Release artifact

Download `PulseMonitor-Setup.exe` and verify its published SHA-256 digest before running it.

## Upgrade

Upgrade in place over the existing 1.x installation. Existing targets, history, settings, incidents
and database state are retained. PostgreSQL migrations are applied during the upgrade.
