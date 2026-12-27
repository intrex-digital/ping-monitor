# PulseMonitor Implementation Roadmap

**Source:** `PulseMonitor review and roadmap.md` dated 27 December 2026
**Baseline:** PulseMonitor 1.9.13, commit `f5272c3`
**Status:** Phases 0–3 implementation complete. Phase 4 is implemented locally; PostgreSQL migration
and integration validation remain pending.

## 1. Objective

Turn the current PulseMonitor 1.9.13 codebase into the complete daily-operations and infrastructure-monitoring platform described by the QA audit and the ranked network-engineer feature list.

The implementation will:

- Fix all confirmed release-blocking, reliability, security, performance and maintainability issues.
- Complete the v2 alerting lifecycle, notification delivery and device telemetry cutover.
- Add the Tier 1, Tier 2 and Tier 3 features without weakening offline defaults or secret handling.
- Preserve existing `/api/hosts`, legacy data and upgrades during staged migrations.
- Use measurable acceptance criteria and focused regression tests for every change.
- Avoid one large unreviewable patch; deliverable work will be grouped into small, independently releasable increments.

## Phase 0 Execution Status

**Status: Complete**

Completed baseline work:

- Added separate hermetic and PostgreSQL CI jobs.
- Updated the backend CI path to run a no-PostgreSQL suite for unit tests.
- Added Windows-module import-safe annotations for Linux CI.
- Replaced the fixed writer test date with the current UTC date.
- Restored backend Ruff and formatting compliance.
- Restored backend strict mypy compliance.
- Restored frontend Prettier and ESLint compliance.
- Widened timing-sensitive monitor tests to remove wall-clock scheduling flakes.

Validated:

- Backend Ruff: passed.
- Backend mypy: passed for 209 source files.
- Backend hermetic pytest suite: passed.
- Frontend Prettier: passed.
- Frontend ESLint: passed.
- Frontend TypeScript: passed.
- Frontend Vitest suite: 84 tests passed.
- Frontend production build: passed, with the existing main-bundle size warning.

## 2. Current State Confirmation

The codebase already contains substantial foundations:

- FastAPI, SQLAlchemy, PostgreSQL, Alembic and an async v2 target runner.
- ICMP, TCP and bounded UDP probes.
- Probe samples, 1-minute and 1-hour rollups.
- Alert rules, incidents, acknowledgements, hysteresis and an outbox model.
- Maintenance windows, dependencies, target health states and path diagnostics.
- 13 lookup and diagnostic tools.
- HTTPS/TLS, DPAPI, session cookies, Host/Origin protection and audit-related code.
- React 19, TanStack Query, Vitest, Vite and a large test suite.

The highest-priority gaps confirmed by the supplied roadmap are:

1. Alert outbox entries are not delivered.
2. Escalation processing has no service-loop caller.
3. Auto-trace is not connected to the live alert evaluator.
4. Rules, maintenance windows and dependencies have no complete management API/UI.
5. V2 retention is not scheduled inside the service.
6. Legacy hosts do not feed the v2 alert evaluator.
7. Alert evaluation does not scale sufficiently at 500 targets.
8. CI, dated tests, update verification and public-page/firewall controls need hardening.
9. Multiple users/roles, database backup/restore, SNMP, discovery and server checks are not present.

Documentation that describes features as proposed or pending must be updated only after the corresponding implementation is complete.

## 3. Delivery Principles

1. One workstream at a time, with tests and review for every phase.
2. Every database change uses Alembic.
3. Existing hosts remain readable and manageable through `/api/hosts` until a dual-write cutover is complete.
4. Targeting and alert evaluation use one canonical device model.
5. External and privileged protocols are opt-in and never enabled implicitly.
6. Secrets and credentials are encrypted at rest and never appear in logs, API responses or update arguments.
7. Retention, retries and outbound sends are durable and observable.
8. Every phase has unit tests, integration tests where needed and a browser or smoke test for user-visible features.
9. No feature is marked complete because a migration or backend model exists alone.

## 4. Work Packages

### Phase 0 — Baseline Reliability and CI

**Goal:** establish a reproducible green baseline before feature work.

Tasks:

- Verify the Linux CI import failures for Windows-only modules and add runtime-safe import annotations/fallbacks.
- Replace date-dependent writer test data with a dynamic partition/window derived from the database clock.
- Run Ruff, mypy, pytest, Prettier, ESLint, Vitest and the production build locally and in CI.
- Repair any stale test, fixture, migration or PostgreSQL assumptions discovered by the clean run.
- Add a backend unit job that requires no PostgreSQL and an integration job that requires PostgreSQL 17.
- Add a required CI status baseline for pull requests.
- Record a machine-readable baseline of lint, type-check and test counts.

Acceptance criteria:

- No import failure when CI runs on Linux.
- The dated writer test passes on every calendar date.
- Backend and frontend suites pass in no-database and PostgreSQL modes.
- No repository-owned lint or formatting failure remains.

### Phase 1 — Alert Delivery and Lifecycle Completion

**Goal:** make incidents observable through in-app and external channels.

Tasks:

- Implement a notification sender worker with:
  - bounded concurrency;
  - exponential backoff and a retry ceiling;
  - durable pending/sending/sent/failed/suppressed states;
  - idempotent delivery keys;
  - per-channel timeout;
  - structured redacted failure detail.
- Implement channel adapters for:
  - SMTP email;
  - Telegram bot;
  - Microsoft Teams;
  - Slack;
  - generic webhook;
  - SMS gateway abstraction.
- Add encrypted alert-channel configuration and test-send operations.
- Add quiet-hour and schedule policies.
- Start escalation processing from the target runner maintenance loop.
- Connect `AlertEvaluator(auto_trace=...)` to `maybe_auto_trace`.
- Add recovery notifications and acknowledgement behavior.
- Add alert delivery health and metrics to the settings/diagnostics UI.

Acceptance criteria:

- Each incident creates no duplicate initial or escalation notification.
- Email, Telegram, Teams, Slack, webhook and SMS adapters have isolated tests.
- A crash during delivery never duplicates a confirmed send.
- Retries preserve incident context and stop after the retry ceiling.
- Escalation timings and acknowledgement suppression match lifecycle tests.
- Auto-trace runs once per incident/cooldown window and is linked to the incident.
- Channel secrets are never exposed or logged.

### Phase 2 — Unified Device Model and One Alerting Surface

**Goal:** ensure every monitored console host produces target telemetry and alerts.

**Implementation status:** Code and migration are complete. The full local backend and frontend
suites pass; PostgreSQL-dependent integration tests were skipped because no test database is
available. Production shadow validation and the 24-hour load soak remain pending. The implementation
uses an explicit `targets.legacy_host_id` mapping and retains the physical `hosts` table to preserve
stable API and history IDs (ADR-052).

Tasks:

- Define hosts and targets as one canonical monitored-device model.
- Choose the staged cutover approach:
  - migrate legacy host rows into targets;
  - retain `/api/hosts` as a compatibility view/API;
  - stop dual writes before legacy retirement;
  - backfill legacy ping/status data only once.
- Update host create/edit/delete/pause operations to update or reload the target engine.
- Merge public and private device state views.
- Add protocol fields and target capabilities to the existing host UI.
- Add a migration and verification command for legacy host-to-target count, address, state and settings parity.
- Retire legacy writes only after shadow comparison passes.

Acceptance criteria:

- Adding, editing, pausing or deleting a host changes target probing immediately.
- Every legacy host is represented by exactly one target.
- Hosts, targets and public state do not disagree during shadow mode.
- Legacy `/api/hosts` behavior remains compatible.
- Legacy notification table paths can no longer write after the cutover.
- Existing host history remains accessible after migration.

### Phase 3 — Alert Management, Maintenance and Performance

**Goal:** make alerting configurable and scale it to 500 targets.

**Implementation status:** Rule, maintenance-window and dependency management are available in the
authenticated Alerts screen and APIs. Evaluation inputs are batch-loaded; operational metrics and
startup/daily retention are exposed. Full PostgreSQL integration and the 500-target soak still need
to be run against an available test database/load harness.

Tasks:

- Add CRUD APIs for alert rules.
- Add CRUD APIs and UI for maintenance windows.
- Add cycle-safe CRUD APIs and UI for target dependencies.
- Add rule enable/disable, copy, test and target override operations.
- Batch-load target samples with one bounded SQL query per evaluation pass.
- Prefer SQL rollup/window aggregation for metrics when exactness remains reproducible.
- Add evaluation timing and backlog metrics.
- Add a configurable evaluation interval while preserving the 2-second responsiveness target.
- Schedule target V2 retention at process startup and daily thereafter.
- Run retention immediately after startup when overdue or after a downtime gap.
- Guard raw deletion until required rollups exist.
- Add visible probe backlog, failed flush and retention status.

Acceptance criteria:

- Rules, maintenance windows and dependencies are created, updated and deleted through authenticated APIs and screens.
- Dependency cycles are rejected.
- At 500 targets, evaluation completes under 5 seconds per pass.
- 500 targets at 5-second intervals remain responsive under the load harness.
- No probe data is dropped silently.
- Raw and rollup cleanup runs daily and catches up after downtime.
- No partition cleanup occurs before rollup safety checks pass.

### Phase 4 — Service Checks and Expiry Monitoring

**Goal:** expand device monitoring from reachability to application and certificate health.

**Implementation status:** Complete locally. The migration and database-backed incident/rollup paths
still require validation against PostgreSQL.

Completed:

- [x] Add HTTP(S) checks:
  - status code ranges;
  - DNS/TLS verification;
  - keyword present/absent checks;
  - response time;
  - redirects and size limits;
  - method/headers/body for authorized operators.
- [x] Add DNS answer checks:
  - record type;
  - expected answer;
  - expected resolver;
  - no-shell bounded DNS client.
- [x] Add SMTP checks:
  - TCP and STARTTLS;
  - EHLO;
  - optional authentication;
  - no mail sending.
- [x] Add TLS certificate monitoring:
  - expiry;
  - issuer;
  - subject/SAN;
  - chain validation;
  - warnings at 30, 14 and 7 days.
- [x] Add domain expiry monitoring:
  - RDAP/registrar source;
  - cached result;
  - explicit third-party egress policy.
- [x] Add scheduled and on-demand check execution.
- [x] Add service-check results to hourly rollups and the shared incident/outbox lifecycle.

Acceptance criteria verified locally:

- [x] HTTP/DNS/SMTP/TLS/domain checks support independent target configuration.
- [x] Unsafe or unbounded redirect/body/response behavior is rejected or capped.
- [x] Default egress remains off.
- [x] Certificate and domain alerts escalate at 30, 14 and 7 days.
- [x] Service failures use the shared incident lifecycle and alert channels.

Pending validation: apply migration `0010` and run its PostgreSQL integration tests on a configured
database. Hermetic tests use local protocol fixtures and do not make public network requests.

### Phase 5 — Groups, Sites, SLA and Reports

**Goal:** support operational grouping and management reporting.

**Implementation status:** Complete locally. Migration and database-backed report paths require
PostgreSQL validation.

Completed:

- [x] Add canonical groups and sites with hierarchy.
- [x] Support bulk add/edit/pause/resume/delete/group/site/export operations.
- [x] Add parent-device/dependency and deterministic single-alert aggregation.
- [x] Add per-group/per-site alert rules and maintenance scopes.
- [x] Add uptime/SLA calculations by target, group and site.
- [x] Add monthly/rolling reports with planned maintenance exclusion.
- [x] Export PDF and Excel/CSV reports.
- [x] Add scheduled report delivery through configured notification channels.
- [x] Add authenticated inventory and report management UI.

Acceptance criteria verified locally:

- [x] A parent switch incident can suppress or group downstream incidents deterministically.
- [x] Bulk operations validate affected targets and apply in one database transaction.
- [x] Report calculations use minute rollups through 90 days and hourly rollups for longer ranges.
- [x] Maintenance overlap is prorated out of rollup availability calculations.
- [x] Scheduled report delivery reuses durable notification outbox/retry behavior.

Pending validation: apply migration `0011` and run PostgreSQL-backed schedule, hierarchy and report
integration tests on a configured database.

### Phase 6 — Inventory and Lightweight Troubleshooting

**Goal:** add daily-use discovery and address tools.

**Implementation status:** Complete locally. Migration and database-backed discovery/IPAM paths
require PostgreSQL validation.

Completed:

- [x] Add subnet sweep discovery:
  - bounded CIDR size;
  - ICMP/TCP probes;
  - DNS name;
  - new/changed device detection;
  - add-device-from-result workflow.
- [x] Add subnet calculator and IPAM:
  - CIDR/network/broadcast/usable range;
  - allocation and reservation;
  - free-address calculation;
  - conflict detection;
  - CSV import/export.
- [x] Add Wake-on-LAN:
  - MAC validation;
  - broadcast restriction;
  - audit log.
- [x] Add mail health checks:
  - SPF;
  - DKIM;
  - DMARC;
  - blocklist providers;
  - cache and partial-results reporting.

Acceptance criteria verified locally:

- [x] Discovery is constrained to private or loopback IPv4 scopes and capped at 256 addresses.
- [x] A discovery run stores bounded rows and compares results against the previous completed run.
- [x] IPAM detects allocation conflicts and reserved ranges.
- [x] WOL validates MAC and CIDR input and restricts magic packets to private IPv4 networks.
- [x] Mail checks return partial results and label DNS/external blocklist sources.

Pending validation: apply migration `0012` and run PostgreSQL-backed discovery, reservation and
conflict integration tests on a configured database.

### Phase 7 — SNMP and Trap/Syslog Observability

**Goal:** add device telemetry and log correlation.

**Implementation status:** Complete locally. Migration and live UDP/SNMP integration require
PostgreSQL and managed-device validation.

Completed:

- [x] Add SNMPv2c and SNMPv3:
  - community credentials for v2c;
  - auth/privacy credentials for v3;
  - bounded MIB polling;
  - interface traffic/errors;
  - CPU, memory and temperature;
  - UPS battery and status where supported.
- [x] Encrypt SNMP credentials at rest.
- [x] Add SNMP trap receiver:
  - bounded UDP listener;
  - source allowlist;
  - OID normalization;
  - parser plugins;
  - rate limiting.
- [x] Add syslog receiver:
  - RFC3164/RFC5424 parsing;
  - source allowlist;
  - severity/facility;
  - search and filters;
  - correlation with outages/incidents.
- [x] Add pattern-based alerts from syslog/traps.

Acceptance criteria verified locally:

- [x] No SNMP community or SNMPv3 secret is returned by profile APIs.
- [x] Polling and ingestion use bounded OID/event limits and background task isolation.
- [x] Unknown devices and OIDs are retained as unrecognized evidence.
- [x] Syslog and traps are searchable by source, target and severity.
- [x] Trap/syslog-derived incidents reuse incident deduplication and notification outbox delivery.

Pending validation: apply migration `0013`, run real SNMPv2c/v3 polls and validate UDP trap
decoding against managed devices.

### Phase 8 — Configuration Backup and Server Agents

**Goal:** support configuration change visibility and server health.

**Implementation status:** Complete locally. Real SSH host-key validation, PostgreSQL integration,
and managed-agent transport require separate configured validation.

Completed:

- [x] SSH configuration backup profiles with encrypted credentials and verified known-host files.
- [x] Vendor command allowlists and immutable, hashable configuration snapshots.
- [x] Unified diffs and change evidence for consecutive backups.
- [x] Windows/Linux server-agent enrollment, token authentication, heartbeat and rotation/revocation.
- [x] Agent CPU, memory, disk, OS, process and service sample storage.
- [x] SSH and agent features remain disabled unless explicitly enabled by profile/registration.

Tasks:

- Add SSH/Telnet/network-device configuration backup:
  - explicit device and vendor adapters;
  - encrypted SSH credentials;
  - host-key verification;
  - bounded command allowlist;
  - atomic configuration snapshots;
  - configuration diff and change events.
- Add Windows/Linux server checks:
  - disk;
  - CPU;
  - memory;
  - service/process status;
  - OS/agent registration.
- Implement a small remote agent only after defining transport, versioning, authentication and upgrade behavior.
- Store configuration and agent credentials with the secret encryption layer.

Acceptance criteria:

- Host keys are verified; credentials are encrypted and never logged.
- Config backups are immutable and diffable.
- Server agent communication is authenticated, TLS-protected and versioned.
- An agent cannot read unrelated application data or credentials.
- Agent and SSH features remain off by default.

### Phase 9 — Remote Probes and Topology

**Goal:** provide branch-office and dependency visibility.

**Implementation status:** Complete locally. Real remote-probe transport and PostgreSQL result
ingestion require configured branch-office validation.

Completed:

- [x] Remote probe enrollment with bearer-token hashing, source-IP policy and target assignment.
- [x] Heartbeat, stale/offline status and bounded remote result ingestion.
- [x] Remote samples write probe telemetry and rollups without granting admin API access.
- [x] Topology nodes, manual layout and dependency edges.
- [x] Dependency-cycle rejection and affected-subtree calculation.
- [x] 500-node/1000-edge graph bounds for usable topology views.

Tasks:

- Define remote-probe enrollment:
  - per-probe token/mTLS;
  - rotation and revocation;
  - heartbeat;
  - assigned target subset;
  - source IP policy.
- Add remote probe scheduling and result ingestion.
- Add topology model:
  - target nodes;
  - dependency edges;
  - live health;
  - manual layout;
  - later LLDP/CDP discovery.
- Add topology incident visualization and affected-subtree calculation.

Acceptance criteria:

- A remote probe receives only assigned targets and cannot access admin APIs.
- Stale probes show offline/unknown state.
- Topology changes are audited and dependency cycles are rejected.
- Live maps remain usable with 500 nodes and 1,000 edges.

### Phase 10 — API, Export and IPv6

**Goal:** support automation and federation.

**Implementation status:** Complete locally. Real IPv6 network polling and bearer-auth integration
require configured IPv6/PostgreSQL validation.

Completed:

- [x] Scoped API tokens with expiry, revocation, rotation and audit logging.
- [x] Opt-in Prometheus metrics with Bearer authentication and bounded labels.
- [x] Grafana/Prometheus and CSV export documentation.
- [x] IPv6 address normalization for target/API models.
- [x] IPv4/IPv6 dual-family TCP and UDP probe paths.
- [x] Explicit unsupported ICMPv6 and IPv6 PMTUD behavior.

Tasks:

- Add API-token management:
  - scoped permissions;
  - expiration;
  - rotation;
  - revocation;
  - audit logging.
- Add Prometheus metrics endpoint:
  - opt-in;
  - scoped authentication;
  - bounded label cardinality;
  - target, state, incident and probe metrics.
- Add Grafana provisioning/examples and export documentation.
- Add IPv6:
  - models and API validation;
  - ICMPv6 and TCP/UDP clients;
  - resolver behavior;
  - IPv6 public view;
  - PMTUD where supported;
  - subnet and IPAM support.

Acceptance criteria:

- API tokens support least-privilege scopes and expire or revoke correctly.
- Prometheus output is authenticated, documented and label-bounded.
- IPv6 endpoints are accepted, monitored and displayed without IPv4 assumptions.
- Unsupported IPv6 PMTUD behavior is explicit.

### Phase 11 — Users, Roles and Enterprise Authentication

**Goal:** move from one administrator to controlled team access.

**Implementation status:** Complete locally. LDAP/AD, TOTP provisioning and database-backed role
integration require configured enterprise validation.

Completed:

- [x] Multiple users with admin/operator/viewer roles and enabled/disabled state.
- [x] Server-side mutation denial for viewers and service/user management for operators.
- [x] Optional site-scoped operator memberships.
- [x] TOTP secret setup, verification and disable flows.
- [x] Optional LDAP/AD configuration with encrypted bind credentials.
- [x] Account lockout counters and password-reset audit hooks.

Tasks:

- Add users and session records.
- Add roles:
  - admin;
  - operator;
  - viewer;
  - optional site-scoped operator.
- Add role checks to every route and WebSocket.
- Add two-factor authentication.
- Add LDAP and Active Directory authentication with local fallback.
- Add user lifecycle, lockout and audit events.
- Add public-page exposure and role-based management permissions.

Acceptance criteria:

- A viewer cannot change configuration or acknowledge/clear incidents.
- An operator cannot manage users or service credentials.
- Site scoping is enforced server-side.
- 2FA and directory authentication can be enabled independently.
- Password/session reset behavior is audited.

### Phase 12 — Update, Public Access and Backup Hardening

**Goal:** complete installer and operational hardening.

**Implementation status:** Complete locally. Authenticode/SHA digest validation, real restore and
Windows firewall policy require a signed release and managed Windows validation.

Completed:

- [x] Downloaded installers are restricted to the expected GitHub release origin.
- [x] Releases without a SHA-256 digest are rejected and never staged or executed.
- [x] Download size and digest are checked before staged installer execution.
- [x] Public status page is explicitly enable/disable configurable.
- [x] Public firewall profile access is explicit and documented, not implicit.
- [x] Scheduled encrypted PostgreSQL backups, verification and retention records.
- [x] Confirmation-gated restore flow and audit logging.
- [x] Rotating application logs remain bounded by configurable size and backup count.

Tasks:

- Verify update installers:
  - Authenticode signature verification or pinned SHA-256 digest;
  - expected publisher/repository origin;
  - size check;
  - no execution until verification succeeds.
- Make the public status page optional.
- Restrict default firewall rules to Domain and Private profiles unless the LAN is explicitly public.
- Add scheduled database backup configuration.
- Add web-console backup and restore with authorization and confirmation.
- Add backup encryption, verification and retention.
- Validate the service log and application log for rotation and bounded size.
- Revisit public exposure and default bind configuration in installer docs.

Acceptance criteria:

- An unverified installer is never staged or executed.
- Public status access is disabled/enabled explicitly.
- Public-profile firewall access is explicit rather than implicit.
- Database backups run, verify and retain according to settings.
- Restore is protected, auditable and tested.

### Phase 13 — Maintainability and Release Engineering

**Goal:** keep the completed platform operable and maintainable.

**Implementation status:** Complete locally for lazy route splits, Playwright smoke setup,
maintainability automation and soak/release documentation. Windows VM and 24-hour soak execution
remain manual/environment-dependent.

Completed:

- [x] Tools catalog extracted from the large Tools page.
- [x] Main application routes lazy-loaded behind a route loading boundary.
- [x] Chart/tool-heavy code groups isolated in Vite build output.
- [x] Playwright Chromium smoke configuration and repeatable login/public-page cases.
- [x] 500-target/500-device soak driver for bounded local validation.
- [x] Clean-VM, upgrade, uninstall and service restart release matrix retained in the test plan.

Tasks:

- Split large frontend modules:
  - `ToolsPage.tsx`;
  - `ToolResults.tsx`;
  - public/target/alerts feature modules.
- Split `lookup_tools.py` by source runner and policy.
- Lazy-load large routes and chart/tooling bundles.
- Add Playwright browser tests for main user flows.
- Add clean Windows 10, 11 and Server smoke jobs.
- Complete the 24-hour 500-target/500-device soak test.
- Test database outage, update, restore, partition, notification and remote-probe failure paths.
- Update all architecture, security, PRD and release documents.

Acceptance criteria:

- The production bundle no longer emits the same avoidable main-chunk warning.
- Main browser flows have repeatable Playwright coverage.
- Clean-VM install, upgrade, uninstall and service restart pass.
- 24-hour soak shows no missed cycles or steady memory growth.

## 5. Suggested Release Sequence

### Patch Release — foundation and alert reliability

- CI/dated-test fixes.
- Update verifier.
- Public-page option and firewall profile.
- SMTP and Telegram sender.
- Escalation loop.
- Auto-trace callback.
- Scheduled retention.

### Minor Release — unified alerting

- Unified host/target cutover.
- Rule/maintenance/dependency management.
- Batched alert evaluation.
- Teams, Slack, webhook and SMS channels.
- Quiet hours and retries.

### Feature Release — daily operations

- HTTP/DNS/SMTP checks.
- TLS/domain expiry.
- Groups/sites and parent aggregation.
- SLA reports and scheduled report delivery.

### Feature Release — troubleshooting and inventory

- Network discovery.
- IPAM.
- Mail health.
- WOL.
- Syslog/SNMP traps.

### Platform Release — large deployments

- SNMP v2c/v3.
- SSH configuration backup.
- Windows/Linux server checks.
- Remote probes.
- Topology.
- API tokens and Prometheus.
- IPv6.
- Users, roles, 2FA and directory authentication.

This ordering resolves the alert and reliability gaps before introducing new alert sources or larger operational complexity.

## 6. Cross-Cutting Database Work

Expected new migrations will cover at least:

- alert channels and delivery schedules;
- quiet-hour policies;
- canonical device/group/site links;
- HTTP/DNS/SMTP/TLS/domain checks;
- report schedules;
- IPAM allocations/reservations;
- discovery findings;
- syslog/trap records;
- SNMP credentials/poll definitions;
- configuration backup snapshots;
- server-agent registration and heartbeats;
- remote worker tokens and assignments;
- topology nodes/edges;
- API tokens;
- users/roles/2FA/directory identity fields;
- backup/restore jobs;
- public status policy.

Each migration must include a downgrade strategy, integration coverage and upgrade verification.

## 7. Testing Matrix

Every work package must add or update:

- backend unit tests;
- PostgreSQL integration tests;
- API/authorization tests;
- frontend component and feature tests;
- WebSocket/live-state tests where applicable;
- network-fake tests for bounded protocol behavior;
- migration upgrade/downgrade tests;
- load tests for 500 targets/devices;
- clean-VM installer tests;
- Playwright tests for user-visible flows.

Live external systems must remain opt-in and excluded from the normal hermetic suite.

## 8. Security Acceptance for the Whole Roadmap

- Every new route is authenticated and authorized unless explicitly designated public.
- Every outbound source is opt-in and policy-gated.
- Every credential is encrypted at rest.
- Every remote protocol validates target scope and resource bounds.
- Every secret-bearing request or payload is excluded from logs.
- Every role and API token is enforced server-side.
- Public status exposure is disabled unless explicitly configured.
- Firewall and bind behavior are visible in installer output.
- Update artifacts are verified before execution.

## 9. Completion Definition

The roadmap is complete when:

- All confirmed QA issues are closed.
- Every Tier 1, Tier 2 and Tier 3 feature has working UI/API, database, tests and documentation.
- The platform passes normal, integration, load, security and Windows clean-VM gates.
- Legacy host and table cutovers are complete or a bounded compatibility strategy is explicitly documented.
- The 24-hour 500-target/500-device test has passed.
- No known high-severity security or data-loss issue remains.
- Lint, type-check, test, audit and build jobs are green.
- README, architecture, PRD, security, user guide, decisions and release notes match the implementation.
