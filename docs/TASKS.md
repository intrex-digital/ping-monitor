# Tasks

Build PingMonitor one task at a time. Never ask AI to build the whole application in one prompt.

## Workflow

```
Pick the next task -> Implement -> Test -> Review -> Mark complete -> Next task
```

For each task:

1. Read `RULES.md` and the documents the task touches.
2. Do only that task. Plan first if it is large.
3. Run tests, lint and type checks.
4. Review the change, then commit it with the task ID.
5. Tick the box.

**Prompt to use:** "Implement TASK-0XX from TASKS.md. Follow RULES.md. Do not start the next task. Tell me how you tested it."

Tasks are in dependency order.

## Phase 1: Setup

- [x] **TASK-001** Initialize Git, folder structure and documents. *Done: layout matches ARCHITECTURE.md.*
- [x] **TASK-002** Set up the Python backend with FastAPI, pytest, ruff and mypy. *Done: health endpoint passes its test.*
- [x] **TASK-003** Set up React, TypeScript, Vite, Tailwind, ESLint, Prettier and Vitest. *Done: build and checks pass.*
- [x] **TASK-004** Add design tokens, Inter font and base components (button, input, card, badge, dialog, table). *Done: matches DESIGN.md, works offline.*

## Phase 2: Prove the Risky Parts

- [x] **TASK-005** Ping one host through the Windows ICMP API. *Done: returns latency, timeout and error results.*
- [x] **TASK-006** Ping 500 targets concurrently. *Done: finishes within the 5-second interval, resource use recorded.*
- [x] **TASK-007** Package a minimal backend as a Windows service running as `LocalService`. *Done: installed as `NT AUTHORITY\LocalService` with an immediate automatic start, it pings `8.8.8.8` in about 31 ms after a reboot with nobody signed in.*

## Phase 3: Database

- [x] **TASK-008** Configure PostgreSQL, SQLAlchemy and Alembic for development. *Done: PostgreSQL 17.9 on port 15432, async engine and session factory, Alembic reading the URL from the environment.*
- [x] **TASK-009** Create all tables and daily partitions. *Done: migrations run on an empty database, and `alembic check` reports no drift between the models and the schema.*
- [x] **TASK-010** Add repositories with integration tests. *Done: hosts, ping results, status events and settings repositories, with 28 integration tests against a real PostgreSQL.*

## Phase 4: Monitor Engine

- [x] **TASK-011** Build the scheduler and DNS cache. *Done: the first round is spread across the interval, hostnames are cached for five minutes, and a name that will not resolve is recorded as a failed ping.*
- [x] **TASK-012** Build the Up, Suspect and Down state tracker. *Done: every transition is tested with a fake pinger.*
- [x] **TASK-013** Build the batch writer and outage buffer. *Done: pinging continues while the database is stopped, and the buffered results are written once it returns.*
- [x] **TASK-014** Record up/down events, including after a service restart. *Done: only a real Down opens an event, and an engine built after a restart closes the outage it finds already open.*
- [x] **TASK-015** Add hourly summaries and retention cleanup. *Done: a day past retention is summarised into `ping_hourly` and then its partition is dropped.*

## Phase 5: Authentication

- [x] **TASK-016** Create the admin account, password hashing and sessions. *Done: Argon2id hashes, server-side sessions that store only a hash of the token, and a script that sets the password.*
- [x] **TASK-017** Build the login page, logout and protected routes. *Done: every route except signing in needs a session, and the React app sends a visitor to the password form.*
- [x] **TASK-018** Add failed-login slowdown and tests for unauthorised access. *Done: delays double from 1 s to 30 s, ten failures block for five minutes, and a test reads the route list so a new route cannot be left open by accident.*

## Phase 6: Hosts and Import

- [x] **TASK-019** Host API: add, edit, remove, pause, with validation. Engine picks up changes without restart. *Done: the engine the API starts reloads its hosts on every change.*
- [x] **TASK-020** App layout with sidebar and top bar. *Done: the sidebar collapses to icons and then to a menu, and the top bar carries the title and the account.*
- [x] **TASK-021** Hosts page and form, with search, sort and filter. *Done: search, a state filter, sortable columns, an add and edit dialog, and a confirmation before removing.*
- [x] **TASK-022** CSV and TSV parsing and preview API. *Done: handles duplicates, invalid rows and encoding.*
- [x] **TASK-023** Import screen and sample file. *Done: 100 hosts import in one step.*

## Phase 7: Live Dashboard and History

- [x] **TASK-024** WebSocket live updates with reconnect. *Done: a complete snapshot a second over one socket, and the browser reconnects with a delay that doubles from 1 s to 30 s.*
- [x] **TASK-025** Dashboard with summary cards, warning state and live table. *Done: five cards that filter the table, a warning state from the stored thresholds, and a banner when the connection drops.*
- [x] **TASK-026** Statistics API: TX, RX, success, loss, min, average, max. *Done: one window of 1h, 24h or 7d, with the points for the latency chart.*
- [x] **TASK-027** Host detail page with latency chart and time ranges. *Done: TX, RX, success, loss and the latency range, a Recharts line with gaps and red markers for failures, and 1h, 24h and 7d.*
- [x] **TASK-028** Event log API and Logs page with filters and outage duration. *Done: filter by host and by still down or recovered, and an outage that is still running is measured to now.*
- [x] **TASK-029** Settings page: interval, timeout, thresholds and password. *Done: the form saves and is applied to the running engine at once, and a password change signs every session out.*

## Phase 8: Network Tools

- [x] **TASK-030** On-demand ping service and API with limits. *Done: 1 to 20 packets, streamed a line at a time over the live channel.*
- [x] **TASK-031** Traceroute using increasing TTL. *Done: hop limits from 1 to 30, a router that answers is a hop, and the trace stops when the destination replies or cannot continue.*
- [x] **TASK-032** Tools page with streaming, search and filtering. *Done: start a ping or a traceroute, watch the lines arrive, and search or filter them.*

## Phase 9: Installer

- [x] **TASK-033** Build the frontend and backend into one distributable. *Done: one 41.4 MB folder whose executable serves the dashboard, the assets and the API, verified by starting it and fetching each.*
- [x] **TASK-034** Installer: bundle PostgreSQL, create the database and generate credentials. *Done: initdb with a generated superuser password, the role and database created, and the connection string stored under machine-scope DPAPI.*
- [x] **TASK-035** Installer: IP, port and admin password screens, with port check. *Done in the Inno Setup script: three pages, the port checked before the page is accepted, and the password confirmed.*
- [x] **TASK-036** Register services, add firewall rule and shortcut. *Done: the service is registered as LocalService with an automatic start and both are read back, then the firewall is opened and the shortcuts written.*
- [x] **TASK-037** Upgrade with backup, and uninstall with keep-data option. *Done: an upgrade dumps the database before replacing files, and the uninstaller asks whether to keep the data.*

## Phase 10: Release

- [ ] **TASK-038** End-to-end tests of the main user flows. *Partial: `backend/scripts/qa_smoke.py`
  drives every HTTP surface and the WebSocket, and CI runs it against PostgreSQL. A browser-driven
  Playwright suite for the rendered screens is still missing.*
- [ ] **TASK-039** 24-hour load test with 500 hosts. *Not run. `scripts/benchmark_ping.py` measures the
  pinger (2.61 s for 500 hosts), not a day of writes and retention.*
- [ ] **TASK-040** Security and accessibility review. *Partial: every `SECURITY.md` HTTP control is
  implemented and tested; no independent accessibility audit has been done.*
- [ ] **TASK-041** Test on clean Windows 10, 11 and Server machines.
- [ ] **TASK-042** Write the user guide, then check every PRD success criterion. *Partial: the guide is
  `docs/USER-GUIDE.md` and every criterion is walked there; criterion 9 (monitoring after a reboot)
  still depends on the clean-VM run.*

## Phase 11: Production readiness (1.1.0)

- [x] **TASK-043** Fix the uninstaller and prove the installer scripts are valid at build time. *Done:
  the stray ` = 'name'` statement is gone; `build-installer.ps1` parses every script and rejects an
  operator at the start of a statement; the installer compiles at 74.6 MB.*
- [x] **TASK-044** Make the upgrade backup authenticate, stop the services before replacing files, and
  make every installer failure fatal with a rolled-back install. *Done: `--backup-database` reads the
  DPAPI URL; `stop-services.ps1`; `AbortInstall` raises after removing partial services.*
- [x] **TASK-045** Validate the dashboard address, bind loopback as well, choose a free database port,
  and remove plaintext credentials from disk. *Done.*
- [x] **TASK-046** Add the HTTP edge controls from `SECURITY.md`: Host, Origin, headers, docs off,
  loopback probe, audit log, upload and tool limits, interval floor. *Done, with tests.*
- [x] **TASK-047** Make the monitor resilient: deleted-host results, database-down start up, log
  rotation. *Done, with tests.*
- [x] **TASK-048** Finish the design requirements: loss warning, live host state, log date filter,
  connection indicator, `aria-live`, card layout, 4-second messages, session expiry. *Done, with tests.*
- [x] **TASK-049** Aggregate the chart over the whole window and resolve hostnames in the tools. *Done,
  with tests.*
- [x] **TASK-050** Add CI and the regression tests for every 1.1.0 fix. *Done: backend, frontend,
  end-to-end and audit jobs; 17 frontend files and the backend suite green without a database.*
- [x] **TASK-051** Bring the documents back in step with the product and record ADR-012 to ADR-014.
  *Done.*
- [x] **TASK-052** Create the PostgreSQL cluster as `LocalService`, repair a data directory left by an
  older version, and report the WinSW and initdb logs when the database will not start. *Done: a
  one-shot Scheduled Task runs `initdb` as the service account, with an administrator fallback that
  gives the files to that account; the dialog now names the real log.*
- [x] **TASK-053** Fix the three installer defects found by installing on the real machine: the unset
  role variable, the PowerShell stderr abort during migration, and the ACL change that emptied open
  log files. *Done and verified by installing 1.1.2 on this device.*
- [x] **TASK-054** Fix the statistics chart query, and make `--version` and the setup modes work
  without reading the protected configuration. *Done: compiling test plus a 16/16 end-to-end run.*
- [x] **TASK-055** Support unattended installation (`/ADDRESS`, `/PORT`, `/PASSFILE`) and capture every
  installer script's output. *Done: used for the verified install on this machine.*
- [x] **TASK-060** Make the public status page the landing page, add **Go to Console**, move Settings
  to its own page and put one shared top bar on every page. *Done and checked on screen.*
- [x] **TASK-061** Simplify the top bar: brand only, no page name; public variant only **Go to
  Console**; restore full width on Settings and Tools. *Done and checked on screen.*
- [x] **TASK-058** Convert the console to a single-page application without a sidebar: full-width top
  bar, dialog-based sections, dedicated Logs page and fluid layout. *Done and checked at desktop and
  phone widths.*
- [x] **TASK-059** Add the public read-only `/view` page and `GET /api/view`, keeping host management
  console-only. *Done; management routes still answer 401 without a session.*
- [x] **TASK-056** Build the reference monitoring grid: numbered rows, Description/Host, live counters,
  last-ten-minute statistics, status duration, per-row Delete/Reset, CSV export and reset endpoints.
  *Done, covered by tracker/route tests and checked on screen.*
- [x] **TASK-057** Apply the reference teal as the product accent and skip the port check when
  upgrading an existing install. *Done: `#3F7F8C`, hover `#336A75`; 1.1.2 → 1.1.3 upgrade preserved
  the hosts.*

## Phase 12: Version 2 probe telemetry and alerting (documented, not started)

The design is in `PROBE-TELEMETRY-AND-ALERTING.md` and ADR-019…025. The design and schema are complete;
the runtime tasks below are not, and the product keeps using the v1 path until they are.

- [x] **TASK-062** Document the probe telemetry, rollup, worker and alert design; update the PRD,
  architecture, security, design, test plan and decisions. *Done — documentation only.*
- [x] **TASK-063** Migration 0002: targets, probe_workers, probe_samples partitions, rollups, states,
  health events, rules/incidents, baselines, maintenance/dependencies, leases; seed worker 1 and the
  starter rules. *Done: `alembic upgrade head` and `alembic check` clean; downgrade/re-upgrade and
  integration tests pass.*
- [x] **TASK-064** Backfill hosts/results/hourly/events into the new tables; freeze legacy writes and
  verify counts and checksums. *Done: `--backfill-v2` (idempotent, default freeze, `--verify-only`),
  mapping + checksum verification, integration tests, and a rerun test. The command is one transaction;
  the runtime still writes legacy tables until TASK-067.*
- [x] **TASK-065** Scheduler with per-target intervals, jitter, bounded concurrency and leases; one
  local worker. *Done: `ProbeScheduler`, `LocalProbeWorker`, `LeaseManager`/`ProbeLeaseRepository`,
  target loader; unit/integration tests for intervals, jitter, concurrency, lease contention/expiry.
  Not started by the service yet; ingestion is TASK-067.*
- [x] **TASK-066** TCP-connect and bounded UDP probe implementations beside ICMP, with DNS timing and
  protocol-specific timeouts. *Done: `TcpProbe`, `UdpProbe`, `ProbeExecutor` (DNS timing, protocol/port
  switch) and worker dispatch; loopback TCP/UDP tests, executor tests and a protocol-forwarding test.
  UDP is strict reply-expected (ADR-025).*
- [x] **TASK-067** Ingestion writer + 1-minute/1-hour rollup builder with idempotency, late samples and
  exact percentiles/jitter/streaks. *Done: bounded `IngestionWriter`, transactional `IngestionService`,
  exact `RollupBuilder` (p95/p99, jitter, loss streak), late 1m recompute and sealed 1h via migration
  0003. State/evaluator work remains TASK-068.*
- [x] **TASK-068** Durable alert evaluator: trigger/clear hysteresis, minimum samples, maintenance,
  dependency suppression, incidents and flap counting. *Done: `AlertEvaluator` with raw-window metrics,
  durable `alert_rule_states`, coalesced incidents, maintenance/dependency suppression, target health
  and flap events; integration tests for Down hysteresis, minimum samples, maintenance, dependency,
  Route Flapping and idempotency.*
- [x] **TASK-069** API/UI: targets, Degraded/Unknown, alert incidents, raw/rollup target detail,
  advanced target fields, public states. *Done: `/api/targets` CRUD + state/samples/series, `/api/workers`,
  `/api/alerts/rules` and incidents, Targets/Alerts pages with advanced fields and detail, Degraded
  public/console states. Legacy `/api/hosts` remains the writer surface.*
- [ ] **TASK-070** Retention/partition maintenance, shadow-mode comparison, legacy-table retirement and
  the 24-hour 500-target load test. *Implementation complete: `--maintenance-v2` partition creation/drop
  with the raw-rollup guard and row retention, `--shadow-compare`, guarded `--retire-legacy`, and a
  synthetic 500-target load harness. The 24-hour 500-target run still needs a dedicated soak window; a
  short smoke run passed.*

## Phase 13 — Path diagnostics (documentation gate complete)

- [x] **TASK-071** Migration `0004`: `trace_runs`, `trace_hops`, `diagnostic_jobs`, indexes, retention
  and ORM models. *Done; `alembic check` clean.*
- [x] **TASK-072** Path probe engine: ICMP MTR, per-hop statistics, rate-limit heuristic, path hash,
  PMTUD, TCP timing, reverse DNS/ASN enrichment. *Done for ICMP; UDP/TCP hop discovery reports an
  explicit raw-socket capability error and TCP timing is separate.*
- [x] **TASK-073** Diagnostic job queue and API with interactive/scheduled limits, deadlines, audit,
  cancellation and retention. *Done: persisted jobs/traces, per-target/per-worker limits, 15 s/30 s
  deadlines, `/api/diagnostics/*` and target trace history.*
- [x] **TASK-074** Tools UI: path-diagnostics panel, hop table, PMTUD table, ASN/DNS, path-change
  evidence and target trace history. *Done: MTR/PMTUD/TCP panel with hop table and summaries; PMTUD
  points are shown in the job summary.*
- [ ] **TASK-075** Evaluator auto-capture on Down/quality incidents, route-change annotation and MTU
  blackhole finding, plus soak/load validation. *In progress: auto-trace trigger flow and the bounded
  MTU search are documented; implementation uses a persisted 10-minute cooldown, incident linkage and
  a ≤10-probe IPv4 DF search (ADR-030/031). Auto-trace service/cooldown/MTU search are implemented;
  wiring the callback into the live v2 evaluator and route-change annotations remain.*
- [x] **TASK-076** ICMP-filtering fallback and tuning controls: TCP/DNS escalation on 100% ICMP
  silence, silent-hop preservation, filtered-MTU comparison, clean/noisy profiles and per-target
  `alert_overrides_json`, plus noisy-link/upstream-outage verification. *Done: fallback evidence in
  diagnostic job summaries, `icmp-filtered` MTU class, target profile/override fields migration 0006,
  evaluator effective thresholds, target form controls. Noisy-link/upstream-outage field simulation
  remains a manual check.*

## Phase 14 — Incident lifecycle (documentation gate complete)

- [x] **TASK-077** Migration `0007`: incident dedup/group/ack/escalation/recovery fields, unique open
  key, parent links and `notification_outbox`. *Done; `alembic check` clean.*
- [x] **TASK-078** Evaluator dedup/update, group keys and upstream incident linking. *Done: one open
  incident per dedup key, group key, parent link and recovery summary.*
- [x] **TASK-079** Escalation service with durable timers, acknowledgement API and maintenance pause.
  *Done: tier 0→1→2 timers, acknowledgement pauses, `POST /api/alerts/incidents/{id}/ack`. Maintenance
  pause is inherited from evaluator suppression, not independently queried by the escalation loop.*
- [ ] **TASK-080** Notification payload builder/outbox, UI acknowledge/group view, tests and release.
  *Outbox/payload/UI acknowledge done; group parent view and delivery adapters remain.*

Design: `INCIDENT-LIFECYCLE.md`; ADR-035…038.

Design: `PATH-DIAGNOSTICS.md`; ADR-026…029.

## Phase 15 — Network lookup tools (documentation gate complete)

Design: `LOOKUP-TOOLS.md`; ADR-039…047. The decisions are **Proposed** and await owner approval; the
external flags default to off so the offline install guarantee is preserved. Implement one task at a time.

- [x] **TASK-081** Documentation gate: research the sources and record PRD, architecture, design,
  ADR-039…047, security controls, test cases and this task list. *Done — documentation only; no code,
  schema or installer data changed. ADR-046 supersedes the PRD's "BGP looking-glass integration" non-goal
  when approved.*
- [x] **TASK-082** Lookup infrastructure: flags in `core/config.py`, validators, bounded HTTP/port-43/UDP
  clients, response caps, in-memory caches, shared result types, rate limiting, audit and tests.
  *Done: `network/lookup/` (validation, clients, results, cache), `services/lookups.py`, 82 new unit
  tests; full backend suite 423 passed, Ruff and mypy clean for all changed files. No routes or runners.*
- [x] **TASK-083** MAC Lookup: build-time IEEE OUI registry, longest-prefix reader (MA-L/MA-M/MA-S),
  locally-administered handling, tool runner, API route, UI panel and unit tests (`LOOK-01`).
  *Done: `scripts/build_oui_data.py` generates a 54,817-entry, 1.83 MB `app/data/oui.tsv` with source
  SHA-256 metadata; `build-app.ps1` refreshes and bundles it. `POST /api/tools/mac-lookup` streams
  `started`/`result`/`finished` over the live channel. 22 new backend tests and one UI test; full suite
  445 passed, frontend 67 passed, lint/types clean.*
- [x] **TASK-084** MX Lookup: minimal DNS RR client with UDP/TCP, ID/question validation, TTL cache,
  tool runner, route, UI panel and tests (`LOOK-02`, `LOOK-03`).
  *Done: `network/lookup/dns_rr.py` builds MX queries, validates ID/question/RCODE, follows compression
  pointers safely, retries truncated replies over TCP and caps answers at 20; `POST /api/tools/mx-lookup`
  streams records with a TTL cache. 19 new backend tests and one UI test; full suite 464 passed,
  frontend 68 passed, lint/types clean.*
- [x] **TASK-086** Port Scanner: TCP-connect scan of caller-chosen ports, ≤100 ports,
  bounded concurrency, local-network default with explicit remote opt-in, audit,
  route, UI panel and tests (`LOOK-05`, `LOOK-06`).
  *Done: `network/lookup/validation.py` adds `validate_scan_target` and port presets
  (`common`, `web`, `mail`); `services/lookup_tools.py` adds `PortScanRunner` with
  `DEFAULT_SCAN_WORKERS=32`, `DEFAULT_SCAN_TIMEOUT_MS=800`, `DEFAULT_SCAN_DEADLINE_S=15.0`,
  `_port_state` mapper, and policy/rate-limit checks; `services/tools.py` adds
  `start_port_scan` route handler and `PortScanRequest` model; `api/tools.py`
  adds `POST /api/tools/port-scan`; `tests/test_port_scan.py` has 5 new tests.
  Full suite 485 passed backend, frontend 69 passed, lint clean on core files.
  *Next: TASK-087 (GeoLite2 vs DB-IP, RouteViews guest rate).*
- [ ] **TASK-086** Port Scanner: TCP-connect runner, ≤100 ports, bounded concurrency, local-network
  default with explicit remote opt-in, audit, route, UI panel and tests (`LOOK-05`, `LOOK-06`).
- [ ] **TASK-087** IP Lookup: RDAP plus bundled geolocation, partial-result sources and attribution,
  route, UI panel and tests (`LOOK-07` to `LOOK-10`). Needs approval for any reader dependency and the
  GeoLite2/DB-IP choice.
- [ ] **TASK-088** Domain Whois: RDAP via IANA `dns.json` bootstrap, bounded port-43 fallback, field
  mapping, route, UI panel and tests (`LOOK-11`).
- [ ] **TASK-089** BGP Information: RouteViews prefix/peer v4/v6, RDAP ASN info/Whois, validated HE.net
  graph links, eight-view UI and tests (`LOOK-12`, `LOOK-13`). Requires approval of ADR-046.
- [ ] **TASK-090** Final integration: Tools page layout for the new panels, result-table shapes,
  installer data files and attribution, CI coverage, a manual no-internet run and release notes
  (`LOOK-14` to `LOOK-18`).
