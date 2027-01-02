# PulseMonitor 2.0.27

Published: 2027-01-02

## Changed

- Added a segmented Reports page switcher matching the Groups & Sites style.
- Added a subnet name field to Split into subnets.
- Fixed assigned child subnets so address-table addresses show allocated/customer information.
- Assignment history now loads all assignments on tab open with advanced server-side filters.
- Active assigned roots/subnets are disabled in the assignment dropdown.
- Converted all report and data exports across the app to PDF-only.
- Added shared A4 portrait PDF layout with 18 mm margins, header/footer, date/title/subtitle,
  compact tables, per-record layout, and Page X of Y.
- Existing CSV/XLSX/TXT compatibility paths now return PDF.
- Added tool-result PDF export.
- Preserved import templates, IANA source links, installer/update downloads, metrics and API token
  export scope.

## Compatibility

- Existing CSV/XLSX/TXT export URLs remain as compatibility aliases but return PDF.
- Existing import templates remain CSV.
- Existing scheduled SLA delivery remains PDF.

## Installer

- Windows x64 installer: `PulseMonitor-Setup.exe`
- Size: 93,198,781 bytes
- SHA-256: `83AE1899B12D4BA29CAEDF54D37F0124A74D073475C013F11273B6339376CD81`
- The executable is unsigned, so Windows SmartScreen may warn on first run.