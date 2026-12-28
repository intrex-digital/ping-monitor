# PulseMonitor 2.0.6

Published: 2026-12-29

## Added

- **IP Address Management**: Manage organization-owned IPv4 and IPv6 prefixes by VRF, with
  parent-child hierarchy, allocation metadata, lifecycle state, sites, VLANs, descriptions, and
  tags.
- **Subnet allocation**: Allocate the first available aligned child prefix while preventing overlap
  and concurrent reuse.
- **Address inventory**: Browse large address ranges in bounded pages, search for an exact address,
  and record DNS, usage, device/interface/MAC, owner, department, location, VLAN, site, monitoring
  target, ticket, notes, and custom metadata.
- Export saved address records as CSV.
- **IANA reference**: Search the IPv4 and IPv6 special-purpose registries and explicitly sync both
  official CSV sources as one validated snapshot.
- Added IPAM to Manage navigation and expanded the English/Bangla in-app manual and operator guide.

## Safety and data handling

- Existing IP reservation data is preserved by migration `0019`; matching legacy reservations are
  associated with managed prefixes when those prefixes are registered.
- Address rows are generated and paginated on demand; the application does not materialize every IP
  in a prefix or automatically probe the address space.
- IANA data is reference-only and is never imported as organization-owned address space.
- Prefix edits that would exclude children or recorded addresses are rejected; prefixes with
  children or records cannot be deleted.

## Release artifact

Download `PulseMonitor-Setup.exe` and verify its SHA-256 digest before running it:

`9A90E221DE54E788019F2ECD0D9ED98F7E92B3603CB5A9E2568BB50ED7B1864B`
