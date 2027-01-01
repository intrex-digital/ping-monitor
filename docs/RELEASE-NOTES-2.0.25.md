# PulseMonitor 2.0.25

Published: 2027-01-01

## Changed

- Renamed the Settings switch to **Allow external service checks**.
- The switch now enables public external service checks for HTTP/HTTPS, DNS, SMTP, TLS and
  RDAP/domain expiry checks.
- Local/private targets remain available without the switch.
- Existing `PINGMONITOR_EXTERNAL_LOOKUPS=1` environment override behavior remains supported.
- Air-gapped mode disables the external service-check switch.

## Compatibility

- Existing Settings values remain unchanged.
- Existing external lookup tools continue to use their separate master and RDAP controls.
- Existing public DNS/SMTP/TLS checks continue to honor `PINGMONITOR_EXTERNAL_LOOKUPS=1`.

## Installer

- Windows x64 installer: `PulseMonitor-Setup.exe`
- Size: 93,191,752 bytes
- SHA-256: `982A878B9E02BAABD1A1AEB1BFF276EAABF3A5FCCB09659372B6E0EC59137D83`
- The executable is unsigned, so Windows SmartScreen may warn on first run.
