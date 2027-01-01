# PulseMonitor 2.0.26

Published: 2027-01-01

## Changed

- Stored DNS resolver Settings now apply live and at application startup.
- Primary and secondary DNS resolver values are applied to service checks.
- DNS secondary fallback is used on primary SERVFAIL/REFUSED responses.
- NXDOMAIN remains authoritative and does not fall back.
- SMTP timeout errors now show target, port, operation phase and timeout.
- SMTP implicit TLS support added for port 465.
- Console SMTP defaults infer standard SMTP ports and TLS mode.
- Environment resolver overrides retain precedence over stored Settings.

## Compatibility

- Existing service-check configurations remain unchanged.
- Existing SMTP checks keep their saved port/TLS configuration.
- Existing DNS checks with no explicit resolver use stored Settings after upgrade.

## Installer

- Windows x64 installer: `PulseMonitor-Setup.exe`
- Size: 93,191,868 bytes
- SHA-256: `3332993437532609D789651F5BF4F935F0FAE6E695E8EC0CAE56E1B449124E90`
- The executable is unsigned, so Windows SmartScreen may warn on first run.
