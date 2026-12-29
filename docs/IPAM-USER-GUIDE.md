# IPAM Operator Guide

This guide covers the ISP address-allocation workflows in PulseMonitor. It assumes the user is
signed in and has an administrator or operator role. Viewer accounts can inspect IPAM but cannot
submit changes.

## 1. Open IPAM and understand its workspaces

Open **Manage → IP Address Management**. The first page is the managed-prefix inventory. Use its
tabs to switch among the address table, ISP manager, IANA reference, lease monitoring, and change
history. The **ISP manager** tab contains customer accounts, source blocks, assignments, imports,
prefix operations, reports, and exact-address search.

> **IANA is not your allocation register.** Use the managed-prefix inventory for address space
> acquired from APNIC or an upstream provider. The IANA tab is a read-only protocol reference.

![Managed prefix inventory and hierarchy](../frontend/public/docs/screen-ipam-prefixes.png)

## 2. Register a root allocation

1. In **Managed prefixes**, enter the CIDR exactly as received (for example `198.51.100.0/24` or
   `2001:db8:1200::/40`) and a recognizable name.
2. Select **RIR delegated** for an APNIC allocation, **ISP** for upstream/provider space, or the
   appropriate internal/other source. Set the VRF before adding overlaps.
3. Add source reference, allocation/expiry date, site, VLAN, and description where applicable.
   The separate **Customer / downstream account** field remains for legacy/simple inventory; use
   the structured customer assignment workflow for ongoing subscriber records.
4. Select **Add prefix**. Invalid CIDRs, duplicate roots, sibling overlaps, and children outside a
   parent are rejected.
5. In **ISP manager → Source blocks**, select the new root and record APNIC/upstream source type,
   provider, contract, netname, received date, and any mandatory return date.

Child prefixes should be created from the root using the **Subnet** action rather than manually
typing a child range. This preserves the parent link and allocates only an aligned free range.
Automatic allocation avoids active host records already stored directly on the parent. A prefix in
quarantine cannot be subdivided; release it from quarantine before returning it to allocation.

![Prefix detail and subnet allocation](../frontend/public/docs/screen-ipam-prefixes.png)

## 3. Maintain customers and allocate prefixes

1. Open **ISP manager → Customers** and create a customer with a name. Account code is optional
   but unique when supplied. Add primary and abuse contacts, email, phone, and notes.
2. Open **ISP manager → Assignments** and select the managed prefix and active customer.
3. Choose **Customer assignment** for a directly assigned prefix or **Sub-allocation** if the
   prefix contains smaller child prefixes.
4. Set the start date and order/ticket reference. Optionally select the customer's gateway from
   **Monitoring target**. This points the assignment to the existing PulseMonitor target; it does
   not create a new probe or target.
5. Submit **Assign prefix**. Review the assignment in the history table. Prefixes with active
   assignments cannot be retired or assigned to another customer.

To end a lease, set the effective **Release date** and select **Release** on the active assignment.
The assignment remains in history, and the prefix enters quarantine for the configured period.
After quarantine expires, the old prefix record is retired from active inventory; it is not erased.
Any address records still active when quarantine expires are released with their history preserved.
An address block with child allocations must have those children released or moved first.

![Customer assignment and release history](../frontend/public/docs/screen-ipam-assignments.png)

## 4. Subnet, split, resize, merge, and summarize

### Allocate the first available child subnet

Select **Subnet** beside a parent, choose a name and new prefix length, then **Allocate first free
subnet**. The backend finds the first aligned free range without enumerating every possible subnet.
The resulting child is displayed beneath the parent and is available for assignment or further
subnetting.

### Preview higher-impact operations

Open **ISP manager → Prefix operations**:

- **Split into subnets** accepts a prefix, a longer prefix length, and a count.
- **Resize prefix** changes the selected prefix length only if every existing child and active
  record remains valid.
- **Merge adjacent prefixes** accepts comma-separated prefix IDs and a new name. The selected
  ranges must be compatible and mergeable.
- **Route summarization** takes prefix IDs and returns the minimal set of covering routes.

Always select **Preview operation** first. Confirm the previewed CIDRs and warnings before choosing
**Confirm operation**. A preview is not a reservation: the server revalidates the live database
state when the operation is executed, so a concurrent change can still cause a conflict.

## 5. Record individual IP use

Choose **Address table**, select a prefix, and browse pages or search for an exact IPv4/IPv6 address.
The table generates rows on demand; a large IPv6 prefix is not expanded into millions of database
records. The total is exact, and Next/Previous paging uses an address offset cursor.

Select **Record IP** or **Edit record** to store a hostname/DNS name, state, usage/service, device,
interface, MAC, owner, department, location, customer, dates, site, monitoring target, ticket,
notes, and custom string fields. Network/broadcast rows are displayed as system rows and cannot be
edited as host reservations.

**Release record** removes the address record from current views and CSV export but preserves the
old row and audit event. The address can be recorded again without destroying the released history.
Use **Export records** to download the current recorded address entries for the selected prefix.

![Paginated address records](../frontend/public/docs/screen-ipam-addresses.png)

## 6. Import existing data

Open **ISP manager → Bulk import**:

1. Select a `.csv`, `.tsv`, `.txt`, `.xls`, `.xlsx`, or `.ods` file.
2. Review the JSON mapping. It maps IPAM field names to exact column headers in the file. The
   initial template covers CIDR, name, VRF, source/provenance, customer, assignment dates, status,
   and description.
3. Choose **Preview import**. Check row-level CIDR/name validation and any errors before committing.
4. Select **Commit valid rows** to skip rows marked invalid, or fix the source/mapping and preview a
   corrected upload. A child row cannot be imported if its parent row is skipped.
5. Use **Import history and rollback** to inspect past batches. **Undo import** is available for a
   committed batch only when imported prefixes have no later assignments, address records, or
   related changes. Undo retires those prefixes and keeps audit history.

The server limits each upload to 20 MB, 100,000 rows, 128 columns, and 200 MB expanded workbook
content. Spreadsheet formulas are not evaluated and macros are not supported. Do not rely on an
import preview as a permanent lock: the commit step rechecks overlap, parent, customer, and other
database constraints.

![IPAM import preview with row-level validation](../frontend/public/docs/screen-ipam-import.png)

## 7. Review provenance and APNIC data

**ISP manager → Source blocks** lists root blocks with APNIC or upstream provenance and their
provider/contract dates. The table links to APNIC Whois and BGP.tools for external reference. These
links are informational and do not alter the inventory.

**Export APNIC draft** downloads review-only text for records marked as APNIC. It does not submit
changes to APNIC; operators must verify registry syntax, authorization, contacts, and current
delegation data before using any exported text elsewhere.

## 8. Monitoring and reports

**Lease monitoring** calculates expiry and utilization alerts from saved records. Defaults:

| Setting | Default | Range |
| --- | ---: | ---: |
| Expiry warning window | 30 days | 1–365 days |
| Expiry critical window | 7 days | 1–365 days; cannot exceed warning |
| Subnet utilization warning | 80% | 1–100% |
| Address utilization warning | 80% | 1–100% |
| Quarantine period | 90 days | 1–365 days |

Subnet utilization uses immediate child-prefix address counts; address utilization counts explicit
address records against usable addresses. The monitor refreshes while its workspace is open and
displays in-app warnings. It does not probe addresses or send notifications by email.

**ISP manager → Reports** displays root-block capacity and descendant subnet counts. CSV/PDF
exports are available for blocks, customers, providers, and upstream return obligations. In a block
report, total is the root prefix size; used, reserved, and free are distinct computed categories.
Explicit allocated, DHCP, and reserved host records contribute to those counts unless already
covered by an assigned or reserved prefix. Free space is derived, not preallocated.

![Lease monitoring and capacity reports](../frontend/public/docs/screen-ipam-monitoring.png)

## 9. Find an IP and inspect its history

In **ISP manager → IP search**, enter an exact IP address. Results show the active managed prefix,
VRF, current customer assignment, and assignment history. APNIC Whois and BGP.tools links are
available for external context. The search does not scan every address in a prefix.

**Change history** on the main IPAM workspace shows actor-attributed before/after snapshots and
operation details. Filter by prefix when investigating a subnet or address change. The backend
retains prefix IDs in audit rows when a prefix is retired.

## 10. Troubleshooting

| Symptom | Likely reason / action |
| --- | --- |
| Prefix rejected as overlapping | Check the VRF and parent selection. Active siblings/roots cannot overlap; related space belongs in a strict parent/child hierarchy. |
| Assignment rejected for prefix with children | Choose **Sub-allocation**. Direct customer assignments cannot contain active child prefixes. |
| Prefix cannot be released | Release or move all child prefixes first; use an end date no earlier than the assignment start. |
| Same CIDR appears unavailable after release | The prefix may still be in quarantine. Check the `quarantine_until` date and global quarantine-days setting. |
| Import row rejected | Review the displayed row error and header mapping. Correct or skip invalid rows; ensure each child references an existing or imported parent. |
| Import undo rejected | A later assignment, address record, or other activity now refers to an imported prefix. The service intentionally blocks undo to avoid erasing subsequent work. |
| No IANA rows are shown | Use **Sync from IANA**. Managed ISP blocks are not populated from this reference registry. |
| No monitoring alerts are shown | Alerts depend on entered allocation/expiry dates and configured thresholds; monitoring is metadata-based, not an external probe. |

## 11. Related documentation

- [IPAM architecture and API design](./IPAM-DESIGN.md)
- [Main user guide](./USER-GUIDE.md)
