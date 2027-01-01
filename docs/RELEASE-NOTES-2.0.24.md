# PulseMonitor 2.0.24

Published: 2027-01-01

## Changed

- Deep-tested Console Service Checks and fixed external HTTP policy separation.
- Air-gapped mode now disables external HTTP checks.
- Private/local hostnames resolve to private addresses without external lookup permission.
- Public hostname HTTP checks follow the dedicated external HTTP setting.
- Target protocol and port now generate sensible HTTP default URLs.
- Service-check deletion now requires confirmation.
- HTTP response details show TLS verification and truncation status.
- Operator/viewer users without assigned sites now receive an empty site scope.
- Existing explicit `max_response_bytes` values remain unchanged.

## Compatibility

- Existing service-check configurations remain unchanged.
- Existing checks keep their saved URL, status range and response limit.
- Existing operator/viewer accounts with no site assignments now see no scoped targets.

## Installer

- Windows x64 installer: `PulseMonitor-Setup.exe`
- Size: 93,194,142 bytes
- SHA-256: `E6BF59AE80949E6E926B55EAF83FE41CD308E58C05705E24E3DA9986EECBDB1C`
- The executable is unsigned, so Windows SmartScreen may warn on first run.
