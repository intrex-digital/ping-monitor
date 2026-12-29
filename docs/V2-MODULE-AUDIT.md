# PulseMonitor v2 module audit

**Date:** 2026-12-30
**Scope:** Console, Targets, Alerts, Logs, Groups & Sites, Reports, Observability, IP Address
Management, Configuration, Topology, Automation, Users, Hardening, Settings and Docs.

This audit records code-level integration and reliability findings. It does not claim that every
external provider, installer configuration or live network path has been exercised.

## Confirmed gaps fixed

### Resource access did not follow assigned sites

User site assignments were stored but request queries and live status were not consistently filtered
by them. Added request-local ORM visibility and write validation for site-linked targets, hosts,
groups, IPAM prefixes and related records. Site assignments include descendants; resources without a
site remain visible; no assignments mean unrestricted access; administrators remain unrestricted.
The policy applies to operators and viewers, and viewer writes are denied. The Users/directory API is
administrator-only.

Tool events were broadcast to all authenticated live subscribers, and retained run snapshots did not
check their requester. Tool runs now record an owner; only that owner can read a snapshot or receive
its live events.

### Query failures were easy to miss

Added a shared error-and-retry UI and connected it to failed requests in Targets, target detail and
service checks, Alerts and notification delivery, Settings, Reports, Observability, Groups & Sites,
IPAM, Configuration, Topology, Users, Automation and Hardening. The Tools diagnostics page also
exposes recoverable query failures. The top-bar monitoring control now reports status-load failures
and disables toggling until status is known.

### Module workflows were disconnected

- Target detail and target rows can open Tools with a target and relevant ports prefilled.
- Groups & Sites' legacy subnet/reservation utilities link to full IPAM, and IPAM explains the
  relationship between the two workspaces.
- User management now exposes the existing update/delete APIs and the TOTP setup, verification and
  disable flows; site assignment behavior is explained in the UI.
- The architecture document now reflects the implemented routes, tools, roles and TLS behavior
  instead of describing network lookups as proposed features.

## Module relationships checked

| Module | Current relationship |
|---|---|
| Console | Legacy `hosts` surface; maps to canonical targets through `targets.legacy_host_id`. |
| Targets | Canonical probe configuration; links to Tools, service checks, samples, incidents and topology. |
| Alerts | Rules evaluate target metrics; incidents connect to service-check failures, delivery and reports. |
| Logs | Reads host/target history for operational investigation. |
| Groups & Sites | Organizes targets; site ancestry drives operator/viewer visibility. |
| Reports | Schedules can be scoped to all, a site, a target or a group; notification delivery uses the outbox. |
| Observability | SNMP and syslog data can participate in observability rules and alerting. |
| IP Address Management | Prefixes attach to sites and assignments can reference targets; legacy utilities remain linked from inventory. |
| Configuration | Backup profiles and managed agents integrate with targets. |
| Topology | Probe workers and target dependency relationships inform impact views. |
| Automation | API tokens, metrics and exports provide programmatic interfaces. |
| Users | Administrators configure accounts, roles, site scopes, TOTP and directory integration. |
| Hardening | Presents hardening and backup operations. |
| Settings | Controls monitor behavior, lookup policy, security and notification setup. |
| Docs | In-app guidance is English/Bengali; architecture documentation is corrected to match the implementation. |

## Remaining limitations

- Tool-run history remains bounded and process-local; it is not durable across restarts or shared by
  multiple app workers.
- Site filtering is centralized for ORM-backed request operations. A future raw SQL or background
  path returning site-scoped data must explicitly apply the same visibility policy. The current API
  raw-SQL health query returns no site data.
- External-provider behavior and deployment-specific TLS configuration still depend on network and
  installation conditions; local tests do not prove provider availability.
- Local PostgreSQL integration coverage depends on a reachable test database; use CI's PostgreSQL
  job for migration and persistence verification.

## Verification

- Backend full `pytest -q` suite passed. PostgreSQL-dependent tests are skipped in this local
  environment.
- Frontend full Vitest suite passed: 28 files, 104 tests.
- Frontend production build, TypeScript typecheck, ESLint and Prettier checks passed.
- Ruff passed for the changed backend modules; `git diff --check` passed.
- These results do not prove external provider availability or production deployment behavior.
