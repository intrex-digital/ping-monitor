# PulseMonitor IP Address Management Design

## Goals

IPAM is the authoritative inventory of address space managed by the organization. It must connect
delegated prefixes, subnet allocations, individual address assignments, monitoring targets, sites,
and IANA's special-purpose address registries in one workflow.

The design covers IPv4 and IPv6, including very large networks. Address rows are generated and
paginated when requested; the database must never create one record for every address in a prefix.

## Concepts and boundaries

### Managed prefixes

A managed prefix is address space the operator is responsible for. It records:

- Canonical CIDR, IP family, address count, and optional parent prefix.
- Human name, lifecycle status, VRF, site, VLAN, and description.
- Allocation source (RIR, ISP, internal, or other), source reference/ticket, allocation date,
  expiry date, and optional downstream customer name.
- Creation and last-update timestamps.

Prefixes form a containment tree. Child prefixes must be wholly contained in their parent. Siblings
and unrelated roots in the same VRF may not overlap. Overlapping private address space is permitted
in different VRFs. Creating a child subnet selects the first aligned, unused subnet of the requested
prefix length; it does not enumerate every possible subnet.

### Address records

The address table is a computed view over a prefix's entire address range. Each row is generated
from its integer offset and enriched with any explicit reservation or monitoring target. IPv4
network and broadcast addresses are shown rather than silently omitted. Rows distinguish network,
broadcast, free, reserved, DHCP, allocated, and target-associated states.

Only addresses with operational information are stored. An assignment can record its DNS/host
name, purpose, device type, interface, MAC address, owner, department, location, VLAN, downstream
customer and lease dates, linked site and target, ticket/reference, notes, and additional key/value
metadata. An unassigned address remains an inexpensive computed row.

The API uses an opaque decimal address-offset cursor and bounded page sizes. The total address count
is serialized as a decimal string so IPv6 counts remain exact in JavaScript. Searching accepts an
exact IP address and never scans a large network.

### IANA reference registry

The reference view imports the IANA IPv4 and IPv6 Special-Purpose Address Registries. These are
reference data, not organization-owned allocations and not a complete list of RIR/customer
delegations. Each record retains the address block, name, RFC, allocation and termination dates,
source/destination/forwardability/global-reachability/protocol-reservation flags, registry family,
source URL, and synchronization time.

Synchronization is a deliberate administrator/operator action against the two fixed official IANA
CSV endpoints. Both downloads must parse successfully before the saved snapshot is replaced. A
failed or partial download leaves the existing snapshot intact. Registry rows are read-only in the
UI and cannot be allocated as organization space by accident. New managed prefixes must be recorded
as RIR, ISP, internal, or other allocations; IANA remains reference-only.

### Lease and utilization monitoring

Lease monitoring is derived from prefix and address metadata, not external registry synchronization
or active probing. Configurable settings stored in the shared `settings` table define the expiry
warning window, critical window, direct-child subnet utilization threshold, and recorded-address
utilization threshold. Defaults are 30 days, 7 days, 80%, and 80%, respectively.

Subnet utilization is the sum of immediate child CIDR sizes divided by the parent CIDR size. Address
utilization is the number of directly-associated address records divided by usable addresses (IPv4
network/broadcast excluded for `/0` through `/30`, all addresses count for `/31` and `/32`; all IPv6
addresses count). Expired leases are critical, and approaching expiry is critical inside the critical
window and warning inside the broader warning window. Settings validation requires 1–365-day
windows, critical no greater than warning, and 1–100% utilization thresholds.

### Durable change history

`ipam_audit_events` stores append-only before/after JSON snapshots with actor, operation, object
identifier, prefix/CIDR/address, and timestamp. Prefix history retains its prefix identifier after
the managed-prefix row is deleted, so the audit relation is intentionally not a cascading foreign
key. Event types cover prefix CRUD, automatic subnet allocation, address-record CRUD, and monitoring
threshold updates. The API returns at most 200 events per request (100 by default).

## Data integrity and safety

- Canonicalize IP networks with Python's `ipaddress` module and reject invalid address/family input.
- Serialize prefix changes for a VRF in the database, then check overlap and containment before
  writing. Database unique constraints additionally prevent duplicate CIDR/VRF records.
- Never allocate outside the selected parent or reuse a sibling range.
- Keep reservation changes transactional and translate unique-key races into an explicit conflict.
- Preserve existing reservation rows during migration. Backfill their parent-prefix link only when
  an exact managed prefix is created.
- Keep IANA synchronization endpoints fixed in code, enforce response-size and timeout bounds, and
  validate the complete two-family snapshot before replacing it.
- Require a signed-in user for all IPAM operations. Existing application role rules make viewers
  read-only; administrators and operators can manage operational inventory.

## API outline

- `GET /api/ipam/prefixes`: filter managed prefixes by family, VRF, and search text.
- `POST /api/ipam/prefixes`: create a non-overlapping root or child prefix.
- `PUT /api/ipam/prefixes/{id}` and `DELETE /api/ipam/prefixes/{id}`: update or remove a prefix,
  refusing deletion while children or assignments remain.
- `POST /api/ipam/prefixes/{id}/subnets`: allocate the first free child subnet for a requested
  prefix length.
- `GET /api/ipam/prefixes/{id}/addresses`: return a page of computed address rows.
- `POST` / `PUT` / `DELETE /api/ipam/prefixes/{id}/addresses/{address}/reservation`: manage the
  metadata for an individual address.
- `GET /api/ipam/prefixes/{id}/reservations.csv`: export recorded assignments only.
- `GET /api/ipam/iana` and `POST /api/ipam/iana/sync`: search/read and refresh the IANA snapshot.
- `GET /api/ipam/monitoring`: calculate expiry alerts and per-prefix utilization.
- `GET` / `PUT /api/ipam/monitoring/settings`: read and persist the warning thresholds.
- `GET /api/ipam/audit-events`: read the latest durable change events, optionally filtered by
  prefix.

## Integrated UI

IPAM is a first-class item under **Manage** and shares the application shell, authentication,
responsive navigation, accessible controls, and query cache. Its workspaces are:

1. **Prefixes** — add/edit roots, see the containment hierarchy and utilization summaries, and
   allocate a subnet from a selected parent.
2. **Addresses** — choose a prefix, page through all addresses, search an exact address, inspect
   state and related target/site, and add or update detailed assignment data.
3. **IANA reference** — search/filter IPv4 and IPv6 special-purpose ranges and explicitly refresh
   the official source snapshot.
4. **Lease monitoring** — inspect expiry and capacity alerts, utilization by prefix, and adjust
   thresholds.
5. **Change history** — inspect durable actor-attributed before/after events with optional prefix
   filtering.

The former lightweight IPAM panel in Groups & Sites remains available as a compatibility surface
while operators move to the dedicated workspace.

## Delivery order

1. Database schema and safe migration of existing IP reservations.
2. Prefix hierarchy, overlap checks, subnet allocation, paginated address projection, and
   reservation CRUD/export.
3. IANA snapshot synchronization and searchable reference API.
4. First-class integrated UI, navigation, and focused UI/API coverage.
5. Update the operator guide with workflows, field definitions, scaling limits, and IANA source
   semantics.

## Explicit non-goals

- Claiming or registering public address space on behalf of an organization.
- Automatically polling or probing every IP in a prefix.
- Materializing every IP as a database row.
- Treating IANA's special-purpose registry as an authoritative RIR allocation database.
- Silently overwriting operator assignments during registry synchronization.
