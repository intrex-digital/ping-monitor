# PulseMonitor 2.0.18

Published: 2026-12-31

## Changed

- Console devices are no longer listed as Targets automatically. Operators can explicitly add a
  Console-linked device from the Target form without changing its monitoring settings.
- Split Groups & Sites management and Site View into separate pages with a page switcher.
- Console row actions now use icons without visible text labels.

## Verification

- The focused frontend regression tests pass, and the production frontend builds successfully.
- Backend non-PostgreSQL tests pass; all 29 host/target API integration tests pass against an
  isolated PostgreSQL 17.9 test database.
- The packaged executable reports version 2.0.18. Installer size: 92,496,187 bytes. SHA-256:
  `4D0D9E0F708F2DF555FFDE3A2A3D1720F3C8234808EA3A07E7349E139A1E7D70`.
- The OUI registry refresh could not verify TLS, so the installer retains the bundled OUI data.
- A clean-VM installation/upgrade check was not performed.
