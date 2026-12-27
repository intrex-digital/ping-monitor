# PulseMonitor 2.0.1

Published: 2026-12-27

## Fixed

- Fixed in-place upgrades from PingMonitor 1.9.x. Setup now stops the legacy PingMonitor services
  before replacing PostgreSQL files, creates the pre-upgrade database dump with the old application,
  migrates the existing PostgreSQL cluster and configuration, and removes legacy service registrations.
- Fixed installer service commands using the wrong default directory when an upgrade retains the
  former `PingMonitor` installation path.
- An interrupted 2.0.0 install is detected when the old PostgreSQL cluster remains; setup uses the
  legacy application for the backup and refuses unsafe migration if that executable is unavailable.

## Release artifact

Download `PulseMonitor-Setup.exe` and verify its published SHA-256 digest before running it.
