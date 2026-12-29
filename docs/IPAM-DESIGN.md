# PulseMonitor ISP IP Address Management

## Purpose and scope

IPAM is the operational record for IPv4 and IPv6 space managed by the ISP. It tracks root blocks
received from APNIC or upstream providers, smaller customer-facing subnets, customers, assignment
history, address-level records, capacity, and return obligations. The module supplements existing
monitoring targets and sites without creating a row for every possible address.

IANA's IPv4 and IPv6 Special-Purpose Address Registries are imported as reference data only. They
are not a record of address blocks acquired by an ISP and must never be treated as an allocation
source for customer space.

## Address-space model

### Prefix inventory

Each prefix has a canonical CIDR, family, exact address count, name, VRF, lifecycle status and kind.
Optional metadata includes its parent, site, VLAN, description, tags, allocation source/reference,
allocation and expiry dates, and a legacy customer-name field. Root blocks can have separate
registry provenance: source type (`apnic`, `upstream`, or `other`), provider, contract reference,
netname, date received, return date, and notes.

Child prefixes form a hierarchy. A child must be strictly contained in its parent and in the same
VRF. Active sibling ranges cannot overlap; unrelated roots in the same VRF cannot overlap either.
Different VRFs may contain overlapping private address space. The database enforces containment,
overlap and active-prefix uniqueness in addition to service-level validation.

Prefix lifecycle statuses are `active`, `reserved`, `quarantine`, and `released`. Releasing a
customer allocation ends the assignment and places the prefix in quarantine. Quarantine defaults
to 90 days and is configurable from IPAM monitoring settings (1–365 days). Expired quarantine
records are retired from active inventory while their identifiers and history remain. The prefix
delete API and UI action are retirement operations; neither physically deletes prefix history.
Address records still active when quarantine expires are released transactionally with their own
audit events. Direct retirement is refused until active child prefixes, assignments, and address
records are cleared.

### Customers and assignments

Customers have a unique optional account code, contact and abuse details, phone, notes, and active
flag. Customer records are deactivated rather than removed when they have historical references.

Each assignment is a time-bounded history row with customer, prefix, assignment kind, start and end
dates, order/ticket reference, notes, actor, optional import batch, and optional monitoring-target
link. A partial unique index allows only one current assignment per prefix. A prefix with children
must be assigned as a sub-allocation. Release ends the current assignment; it never erases it.
Monitoring-target links let operators associate a customer gateway with PulseMonitor's existing
target inventory.

### Address records

Address rows are computed from the selected prefix and paginated on demand. Only addresses with
operational metadata are stored. A row can include hostname/DNS, purpose, device and interface,
MAC, owner, department, location, VLAN, customer, allocation/expiry dates, site, monitoring target,
ticket, notes, and up to 50 custom string fields. IPv4 network and broadcast addresses are visible
but are not editable as host records. IPv4 `/31` and `/32` and all IPv6 addresses use their full
address count for utilization.

Address-record release is soft: its `released_at` timestamp and audit event are retained, the row is
excluded from current address views and exports, and a replacement current record can be created for
that address. Cursor offsets and total address counts are decimal strings, so large IPv6 values are
not rounded by JavaScript.

## Registry and lifecycle workflows

1. Register the acquired root prefix with its source (`rir`, `isp`, `internal`, or `other`), source
   reference, VRF, and allocation dates.
2. Record APNIC/upstream provenance on the root. Include the provider, agreement reference, received
   date, and mandatory return date when relevant.
3. Use allocate, split, or resize preview to derive child prefixes; verify the exact CIDRs before
   executing. The allocator searches for aligned free ranges and does not enumerate every subnet.
4. Create customer records and assign a prefix. A monitoring target may be linked to the assignment
   as the customer's gateway.
5. Record individual IP services and infrastructure in the computed address table when needed.
6. Release the customer assignment with the effective end date. The configurable quarantine timer
   protects against immediate reuse; expiration moves the old record out of active inventory.
7. Review customer, provider, block-utilization, and return-obligation reports. Export CSV or PDF.

Merge requires adjacent compatible prefixes; resize, merge, split and allocation operations validate
containment and active assignments/reservations. Operations expose a dry-run preview and return an
explicit conflict when the requested change would invalidate existing records.

## Monitoring and reporting

Monitoring derives alerts from stored lease dates and prefix/address usage. Defaults are 30 days
for expiry warning, 7 days for critical expiry, and 80% for subnet and address utilization.
Thresholds and quarantine days are configurable under **Lease monitoring**. The module displays
these alerts in the authenticated UI and computes them when requested; this is not active probing
and does not by itself send email or an external notification.

Root-block reports show total, assigned, reserved, and free address counts; the largest free child
range; descendant subnet counts by prefix length; and assignment recipients. Customer and provider
reports preserve assignment history, and upstream return obligations are identified from provider
metadata. Exports support CSV and PDF. The APNIC export is a review-only text draft and does not
write to APNIC or claim the exported data is ready to publish.
Explicit allocated, DHCP, and reserved host records contribute to usage unless already covered by
an assigned or reserved prefix.

## Import behavior and bounds

Imports support CSV, TSV, text, XLS, XLSX, and ODS with a field-to-header mapping. A batch is first
stored as a preview. Operators review row errors and either skip invalid rows or correct and
re-upload, then explicitly commit the valid rows. Committed batches can be undone only when imported
prefixes have no later assignments, address records, or related changes; undo retires the imported
prefix rows and preserves audit history.

Input limits: 20 MB per upload, 100,000 rows, 128 columns, and 200 MB expanded content for
ZIP-based workbooks. Formula cells are read as values and are never evaluated; macros are unsupported.
Import parsing and commit validation are separate, and commit rechecks current database state to
avoid applying a stale preview blindly.

## Integrity, security and migration

- Prefixes are normalized with Python's IP address library. Database CIDR, GiST exclusion,
  containment triggers and unique constraints provide a second line of defense.
- Prefix operations are serialized by VRF and run transactionally. Race conditions surface as API
  conflicts rather than success-shaped results.
- Existing address reservations are preserved by migration. Their managed-prefix relationship is
  backfilled only on an exact CIDR/VRF match; historical assignment dates are not fabricated.
- Audit events store actor-attributed before/after snapshots and operation details. They are queried
  with a bounded page size and are not cascaded away when a prefix is retired.
- All API routes require an authenticated session. The application's shared request dependency
  makes viewer sessions read-only; administrator and operator permissions follow the common
  application role rules.
- IANA synchronization uses fixed official endpoints with timeout and response-size limits. Both
  registries must parse before the saved snapshot is replaced.

## API surface

- `GET/POST /api/ipam/customers`, `PUT /api/ipam/customers/{id}` — customer directory.
- `GET /api/ipam/registry-blocks`, `PUT /api/ipam/prefixes/{id}/registry` — root-block provenance.
- `GET /api/ipam/registry-blocks/export/apnic.txt` — review-only APNIC draft.
- `GET/POST /api/ipam/prefixes`, `PUT/DELETE /api/ipam/prefixes/{id}` — active inventory, edit,
  and retirement. Delete retains the database record and history.
- `POST /api/ipam/prefixes/{id}/subnets`, `/split`, `/resize`, and `POST /api/ipam/prefixes/merge`
  — preview with `dry_run=true` or execute with `false`.
- `GET/POST /api/ipam/prefixes/{id}/assignments`, `POST /api/ipam/prefixes/{id}/release` — customer
  assignment history and release/quarantine workflow.
- `GET /api/ipam/search?ip=...` — exact IPv4/IPv6 search with matching prefix and assignments.
- `GET /api/ipam/reports/blocks`, `/customers`, `/providers`, `/return-obligations`; corresponding
  `/api/ipam/reports/{name}/export?file_format=csv|pdf` — reports and downloads.
- `POST /api/ipam/imports/preview`, `POST /api/ipam/imports/{id}/commit|undo`,
  `GET /api/ipam/imports` — staged bulk import lifecycle.
- `GET /api/ipam/prefixes/{id}/addresses`, `POST/PUT/DELETE
  /api/ipam/prefixes/{id}/addresses/{address}/reservation` — paginated addresses and explicit
  address records. DELETE releases the record without erasing its history.
- `GET /api/ipam/prefixes/{id}/reservations.csv` — current address records for one prefix.
- `GET /api/ipam/iana`, `POST /api/ipam/iana/sync` — read-only special-purpose reference data.
- `GET /api/ipam/monitoring`, `GET/PUT /api/ipam/monitoring/settings`,
  `GET /api/ipam/audit-events` — alerts, thresholds, and bounded change history.

## Integrated workspaces

The **IP Address Management** page includes managed prefixes and subnet allocation, a paginated
address table, ISP customer/source/assignment management, staged imports, prefix-operation
previews, reports, exact IP search, the IANA reference, lease/utilization monitoring, and change
history. Target and site selectors use existing application inventories. See the [IPAM operator
guide](./IPAM-USER-GUIDE.md) for screen-by-screen procedures and screenshots.

## Explicit non-goals

- Automatically claiming, registering, or changing APNIC/upstream registry records.
- Automatically probing every address in a prefix.
- Materializing every possible IPv4 or IPv6 address as a database row.
- Treating IANA special-purpose ranges as ISP lease/allocation records.
- Silently overwriting customer assignments during IANA sync or import preview.
