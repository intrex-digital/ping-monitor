# PulseMonitor 2.0.20

Published: 2027-01-01

## Changed

- Fixed external HTTP service checks so an explicit `PINGMONITOR_EXTERNAL_LOOKUPS=1`
  environment setting overrides a stored disabled Settings value.
- Split Reports into separate Build report and Scheduled delivery pages.
- Build report exports are PDF-only; CSV and Excel export controls were removed.
- Scheduled reports now carry a complete PDF payload. SMTP adds the PDF as an attachment,
  Telegram sends it as a document, and generic webhooks receive base64 PDF data.
- Simplified IPAM:
  - Managed prefixes now show root prefixes only; subnets are hidden from the main list.
  - Subnet opens a popup listing all descendant subnets with Edit and Remove actions.
  - Address table dropdown lists root prefixes only.
  - Opening a root prefix shows its subnet list with address records.
  - Customer assignment includes root prefix and subnet selection.
  - ISP source blocks are merged into the root-prefix form.
  - Source blocks and bulk import tabs were removed from ISP Manager.

## Compatibility

- Existing IPAM prefixes, source block records, assignments and import batches remain in the database.
- Existing report schedules remain enabled and continue to deliver PDF reports.
- The environment override change requires the 2.0.20 application build; the existing 2.0.19
  installed application may still let stored Settings override the environment.

## Installer

- Windows x64 installer: `PulseMonitor-Setup.exe`
- Size: 93,190,990 bytes
- SHA-256: `DBC8F73B42717A5C9530B6B3CCFA49C225B67804CDA76BC6EB6E7410F23AC12E`
- The executable is unsigned, so Windows SmartScreen may warn on first run.
