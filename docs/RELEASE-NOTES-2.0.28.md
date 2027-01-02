# PulseMonitor 2.0.28

Published: 2027-01-02

## Changed

- Added a modern topology workspace at `Manage > Topology` with target inventory, physical/VLAN/subnet
  views, canvas pan/zoom, device/link inspectors, validation issues, undo/redo, and save.
- Preserved remote-probe management at `/topology/remote-probes`.
- Enhanced `System > Users` with summary cards, search/filtering, a responsive user table, and
  focused add/edit/two-factor dialogs.
- Converted PDF reports to compact table layouts with visible SLA headers, readable nested fields,
  and wide-table section splitting.
- Removed the optional SNMP/observability, configuration/agents, automation API-token,
  hardening/backup, network utilities, and LDAP/AD tools from the UI and backend.
- Removed the associated API routes, services, schemas, models, dependencies, frontend pages,
  and database tables.
- Kept IPAM reservations because managed IPAM still uses them.
- Kept public status available; hardening-controlled public status disablement was removed.

## Compatibility

- Existing installations upgrade through migration `0024_remove_optional_tools`.
- The migration drops optional-tool tables and LDAP directory configuration.
- API-token metrics/export endpoints and LDAP login are removed.
- The migration is intentionally irreversible; downgrade cannot restore removed optional-tool data.

## Installer

- Windows x64 installer: `PulseMonitor-Setup.exe`
- Size: 88,201,767 bytes
- SHA-256: `0662DB1FB8BC82CA5C3BDE07D82C82ADAD252D1B9C4AC0790026FD12FB7833C0`
- The executable is unsigned, so Windows SmartScreen may warn on first run.
