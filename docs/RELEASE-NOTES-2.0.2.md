# PulseMonitor 2.0.2

Published: 2026-12-27

## Fixed

- The installer now treats an empty port as available, recognizes the web port already owned by an
  installed PulseMonitor/PingMonitor process during an upgrade, and rejects ports used by other
  executables.
- Fixed the notification-outbox check-constraint name during migration 0008.
- Fixed migration 0011's PostgreSQL update alias that used the reserved keyword `window`.

## Release artifact

Download `PulseMonitor-Setup.exe` and verify its published SHA-256 digest before running it.

SHA-256: `01BF2C6C0FFD8D62A8810B67B47A0EEA549A2C7C8A923DDDADB912B175C2A0D4`
