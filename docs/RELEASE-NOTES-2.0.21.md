# PulseMonitor 2.0.21

Published: 2027-01-01

## Changed

- Added **Allow external HTTP checks** to Settings → Network Lookup Tools.
- Console host HTTP service checks now use the live Settings value.
- Manual and scheduled service checks apply the setting immediately.
- `PINGMONITOR_EXTERNAL_LOOKUPS=1` overrides the stored setting and enables external HTTP checks.
- `PINGMONITOR_EXTERNAL_LOOKUPS=0` overrides the UI setting and disables external HTTP checks.
- Local/private HTTP targets remain available when external HTTP checks are disabled.
- Public internet HTTP targets require the setting or environment override.

## Compatibility

- Existing Settings values remain unchanged.
- New `external_http_checks` setting defaults to disabled.
- Existing installations should enable the switch in Settings or set
  `PINGMONITOR_EXTERNAL_LOOKUPS=1` before running public HTTP service checks.

## Installer

- Windows x64 installer: `PulseMonitor-Setup.exe`
- Size: 93,194,369 bytes
- SHA-256: `4D973AA94A1DD4AF41015EDC526DAC64CB21475CC942937E1AD19D124BD3ED25`
- The executable is unsigned, so Windows SmartScreen may warn on first run.
