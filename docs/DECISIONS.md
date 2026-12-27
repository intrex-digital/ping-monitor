# Architecture Decisions

This records important technical decisions and why they were made.

**Status:** `Accepted` means it comes from the project requirements. `Proposed` means it was suggested during design and awaits the owner's approval.

**Changing a decision:** do not change one silently. Add a new ADR that replaces it, mark the old one `Superseded by ADR-xxx`, then update `ARCHITECTURE.md`.

---

## ADR-001: Windows only
**Status:** Accepted
**Decision:** Build version 1 for Windows.
**Reason:** It is a stated requirement.
**Consequence:** Windows APIs and services can be used directly. There is no Linux or macOS support.

## ADR-002: Python, React and PostgreSQL
**Status:** Accepted
**Decision:** Python backend; React, TypeScript, Vite and Tailwind CSS frontend; PostgreSQL database.
**Reason:** It is the chosen stack.
**Consequence:** The installer must ship the Python application and PostgreSQL.

## ADR-003: Web UI served by a background service
**Status:** Proposed
**Decision:** The interface opens in a browser. A desktop shortcut launches it. No Electron or native window.
**Reason:** One UI works locally and over the network, and monitoring does not depend on a window being open.
**Consequence:** No tray icon or desktop notifications in version 1.

## ADR-004: One backend process using FastAPI
**Status:** Proposed
**Decision:** The API, web files and monitor engine run in one FastAPI process.
**Reason:** FastAPI supports async work and WebSockets, and one process is simple to install and support.
**Consequence:** Restarting the web server also pauses monitoring.

## ADR-005: Windows ICMP API for ping and traceroute
**Status:** Proposed
**Decision:** Call `iphlpapi.dll` through `ctypes`. Do not use raw sockets or run `ping.exe`.
**Reason:** It does not need administrator rights and avoids starting a process for every ping.
**Consequence:** We maintain the `ctypes` code. Latency has millisecond resolution. TASK-005 to TASK-007 must confirm this approach.

## ADR-006: Bundled, private PostgreSQL
**Status:** Superseded by ADR-012
**Decision:** Install a dedicated instance as its own service, listening only on `127.0.0.1`.
**Reason:** The user installs nothing by hand, and any existing PostgreSQL is left untouched.
**Consequence:** The installer is larger, and we are responsible for PostgreSQL updates.

## ADR-007: Daily partitions and hourly summaries
**Status:** Proposed
**Decision:** Keep raw pings 7 days in daily partitions and hourly summaries 1 year. Do not use TimescaleDB.
**Reason:** Standard PostgreSQL meets the expected load without bundling an extension.
**Consequence:** Partition creation and cleanup are our code. Older data has hourly detail only.

## ADR-008: Down after three consecutive failures
**Status:** Proposed
**Decision:** After one failure, retry every 2 seconds. Mark Down after three failures and Up after one reply.
**Reason:** It avoids false alarms from a single lost packet and meets the 15-second detection target.
**Consequence:** Unstable hosts may switch state often. Thresholds are configurable.

## ADR-009: One local administrator account
**Status:** Proposed
**Decision:** Local login with an Argon2 password hash and server-side sessions. No external identity service.
**Reason:** The product runs offline and version 1 has one role.
**Consequence:** Multiple users would need new design. A password reset tool is needed on the host machine.

## ADR-010: HTTP in version 1
**Status:** Superseded by ADR-048 (18 December 2026)
**Decision:** Serve the interface over HTTP.
**Reason:** Certificates for local IP addresses complicate installation.
**Consequence:** Passwords and sessions can be read on the network. Use only on a trusted network. Revisit before wider use.

## ADR-011: PyInstaller, WinSW and Inno Setup
**Status:** Accepted
**Decision:** Package with PyInstaller, run services with WinSW and build the installer with Inno Setup.
**Reason:** Together they produce one installer without requiring Python or Node.js on the target machine.
**Consequence:** Antivirus tools may flag unsigned builds. Code signing should be planned.

## ADR-012: PostgreSQL is hosted by WinSW as `LocalService`
**Status:** Accepted (12 December 2026). Supersedes ADR-006.
**Context:** 1.0.1 could not create its database on a real machine. PostgreSQL refuses to start under
an administrative token ("Execution of PostgreSQL by a user with administrative permissions is not
permitted"), and PostgreSQL 16 removed the built-in Windows service entry point, so neither
`pg_ctl start` nor `pg_ctl register` works from an elevated installer.
**Decision:** Run `postgres.exe` as the child of a second WinSW service, `PulseMonitorDatabase`, with
the account set to `NT AUTHORITY\LocalService` through `sc.exe`. The application service declares a
dependency on it. Port and listen address live in `postgresql.conf`, not on a command line.
**Consequences:** The database survives a reboot. Both services run as `LocalService`, not
`NetworkService`; the account is configured and read back, because the shipped WinSW build ignores
`<serviceaccount>`. The installer owns PostgreSQL's lifecycle, including upgrades.

## ADR-013: HTTP security controls live at the edge
**Status:** Accepted (12 December 2026)
**Context:** `SECURITY.md` asked for a `Host` check, an `Origin` check, security headers and no API
documentation in production. Routes cannot carry that reliably, and the WebSocket needs the same
`Host` rule as HTTP.
**Decision:** One ASGI middleware (`app/core/http_guard.py`) validates `Host` (an IP literal or one of
this machine's names, on the configured port) and `Origin` on state-changing methods, and adds a
restrictive CSP plus `nosniff`, `frame-ancestors 'none'` and `Referrer-Policy`. Documentation URLs are
registered only when `PINGMONITOR_ENABLE_DOCS` is set. An unauthenticated `GET /healthz` answers only
on loopback, so the installer and a service manager can probe readiness without exposing database
state to the LAN.
**Consequences:** A reverse proxy in front of the product must be added to
`PINGMONITOR_EXTRA_HOSTS`, and its `Host` header must match. The probe is deliberately outside the
"everything needs a session" rule; it reveals nothing to another machine (`404`).

## ADR-014: The address setting is `0.0.0.0`, never blank
**Status:** Accepted (12 December 2026)
**Context:** `PRD.md` said "use the entered address, or the host computer's address if left blank";
`ARCHITECTURE.md` said a blank means `0.0.0.0`. Two documents, two behaviours, and the installer
implemented a third (a required field).
**Decision:** The wizard requires a valid IPv4 address that belongs to this machine, or `0.0.0.0`.
When a specific address is configured the process listens on it **and** on `127.0.0.1`, so the
shortcuts and the person at the machine always work. `0.0.0.0` covers every interface.
**Consequences:** The PRD wording changes (done in the same edit). A typo in the address is caught in
the wizard instead of becoming a service that will not bind.

## ADR-015: The PostgreSQL cluster is created by `LocalService`
**Status:** Accepted (12 December 2026)
**Context:** The installer is elevated, so `initdb` ran as an administrator while `postgres.exe` ran as
`NT AUTHORITY\LocalService`. PostgreSQL's documentation says: "initdb must be run as the user that will
own the server process, because the server needs to have access to the files and directories that
initdb creates." Setup stopped at the database step on real machines, and the failure dialog pointed at
`postgres.log`, which WinSW does not write.
**Decision:** On a fresh install, `initdb` runs through a one-shot Scheduled Task under
`NT AUTHORITY\LocalService`, with the superuser password in a file readable only by that account. If the
task cannot be created, the installer falls back to `initdb` as the administrator and then hands the
data directory to `LocalService` with `icacls /setowner`. An existing cluster left by 1.0.x is repaired
the same way. A failed start now reports the WinSW service log and the `initdb` output.
**Consequences:** The installer depends on the Scheduled Tasks module (present on every supported
Windows). Setup needs a moment longer. A data directory created by an older version is adopted rather
than re-created, so history survives an upgrade.

## ADR-016: Release artifacts are attached by API, not by `gh`
**Status:** Accepted (12 December 2026)
**Context:** The build machine has Git credentials in Windows Credential Manager but no GitHub CLI.
**Decision:** Releases are created and assets uploaded with the GitHub REST API using the stored
credential, passed to the process through the environment and never printed. The release is created
before the asset so a failed upload leaves a page that can be completed rather than a lost release.
**Consequences:** The credential needs `repo` scope. A 75 MB upload can outlive one agent session; the
uploader records progress and a re-run reuses the existing release and reports an already-uploaded
asset.

## ADR-017: Unattended installation uses a password file
**Status:** Accepted (12 December 2026)
**Context:** The installer is driven by a person in normal use, but automated verification and managed
rollouts need the same install without a wizard. The password must not appear on a command line, where
it would be visible to other processes and in the setup log.
**Decision:** `Setup.exe` accepts `/ADDRESS=`, `/PORT=` and `/PASSFILE=<path>`. The password is read
from the file into the installer's memory, written only to the temporary file the application's
`--set-admin-password` mode consumes, and never echoed. The same address, port and password checks the
wizard performs still run before anything is installed. `/VERYSILENT` is supported.
**Consequences:** The caller owns the password file and should delete it after setup. A log of the
setup command line contains the path, not the secret.

## ADR-018: Public read-only status page
**Status:** Accepted (12 December 2026)
**Context:** The console requires a session, but a wall display or a colleague on the same network
needs to know whether the monitored hosts are up. Giving them the administrator password is not
acceptable. The dashboard is a single-page application, so a second public screen can share the bundle.
**Decision:** `/` is a public SPA screen (the landing page; `/view` is an alias). It calls
`GET /api/view`, which has no session dependency and returns only the description, address, state,
latency, loss and when the state began. Notes, groups, settings, counters and every management
operation stay behind the session. The endpoint is read-only. **Go to Console** leads to `/console`,
which requires the session.
**Consequences:** Anyone who can reach the HTTP port can see the monitored hostnames and their state;
that is the point of the page, and it is documented in `SECURITY.md`. The page cannot add, edit, pause
or remove a host, reset statistics or read the outage log. Because the deployment is a local network
app over HTTP (ADR-010), the exposure is the same one the login page already has.

## ADR-019: Raw probe samples are immutable and rollups are separate
**Status:** Accepted (12 December 2026) — schema and backfill landed; runtime pending
**Context:** The current `ping_results` and `ping_hourly` tables answer simple questions but cannot
support exact spike inspection, p95/p99, jitter, per-worker history, or a 2-year trend without scanning
raw rows. Updating a sample after the fact would also make charts and incidents irreproducible.
**Decision:** `probe_samples` is append-only. A correction is a new sample; the only deletes are
retention. `probe_rollups_1m` and `probe_rollups_1h` are derived, recomputable read models written by
the ingestion/rollup builder. Raw samples are kept 14 days, 1-minute rollups 90 days and 1-hour
rollups 2 years (ADR-023); rollups are recomputed from raw while raw exists and become sealed after.
**Consequences:** Storage grows in tiers; a rollup bug can be repaired for the raw-retention window by
recomputing. Queries must state whether they read raw or a rollup. Retention must never drop raw data
before its rollup exists.

## ADR-020: `targets` is canonical; `hosts` is a compatibility view
**Status:** Superseded by ADR-052
**Context:** The requested model needs protocol, port, per-target interval/timeout, payload, DF, DSCP,
site, subnet, tags and worker assignment. The current `hosts` table has none of those and is referenced
by `ping_results`, `ping_hourly` and `status_events`.
**Decision:** Create `targets` as the canonical table, copy every `hosts` row with its id, and keep a
read-only `hosts` view for one release while the API and UI migrate. New telemetry uses `target_id`;
legacy tables keep `host_id` until they are retired. There are no dual writes: the writer switches once,
at stage 3 of the migration, after the backfill.
**Consequences:** A single release has two names for the same entity; the API maps them. Dropping the
view and legacy tables is a later, irreversible release gated on a backup and a parallel run.

## ADR-021: Lease-based scheduling, one local worker first
**Status:** Accepted (12 December 2026) — local scheduler and leases landed; remote deferred
**Context:** The scheduler, probe executor, writer and evaluator must be decoupled, and a second worker
must not probe the same target concurrently. A message broker is not justified for a single Windows
service and would add an offline dependency.
**Decision:** A `probe_leases` row per target is claimed with `SELECT … FOR UPDATE SKIP LOCKED` /
`INSERT … ON CONFLICT` and expires on crash. The first implementation runs one local worker with an
in-memory heap and writes the lease for restart safety. Workers execute bounded ICMP/TCP/UDP probes;
the writer batches samples; the evaluator is a separate loop. Per-target interval and jitter live in
`targets`/the scheduler.
**Consequences:** No broker to operate. A lease adds one small write per schedule and a clock-skew
assumption between workers. A remote worker protocol and token/mTLS enrollment are a later stage
(ADR-024).

## ADR-022: Alerting uses durable trigger/clear hysteresis and incidents
**Status:** Accepted (12 December 2026) — schema and backfill landed; runtime pending
**Context:** A single failed ping is common and must not page anyone. Down/Up transitions need windows,
minimum sample counts, separate clear conditions, maintenance/dependency suppression and a stable
incident identity across restarts.
**Decision:** Rules are evaluated every 15 s over rolling raw/rollup windows. A rule has a trigger
window, a minimum sample count, a clear window and a severity. `alert_rule_states` persists the trigger
and clear timers; `alert_incidents` has one firing row per rule/target/worker and an immutable
`opened_at`. Incidents may be `suppressed` by a maintenance window or an upstream critical Down.
Flapping is counted from `target_health_events`, not from single samples.
**Consequences:** Alert decisions are reproducible and survive restart. The system stores incidents but
does not deliver notifications in this design; notification channels remain a separate decision. A
suppressed incident is visible as suppressed, not silently dropped.

## ADR-023: Tiered retention by partition drop
**Status:** Accepted (12 December 2026) — schema and backfill landed; runtime pending
**Context:** At 500 targets and 5 s, raw samples reach ~121 M rows in 14 days. Deleting rows in place
would bloat the table and block ingestion; keeping everything forever is not affordable.
**Decision:** Raw samples 14 days (daily partitions), 1-minute rollups 90 days (daily partitions),
1-hour rollups 2 years (monthly partitions), health events 1 year. Retention drops whole partitions
after verifying the corresponding rollups exist. A maintenance job creates future partitions and
reports every drop.
**Consequences:** History older than raw retention is available only at rollup resolution. Partition
creation is a required operational job; a missing partition fails ingestion for that day rather than
silently losing rows.

## ADR-024: Remote workers authenticate per worker; enrollment is deferred
**Status:** Accepted (12 December 2026) — schema and backfill landed; runtime pending
**Context:** `probe_workers` exists so a later release can place probes at other sites. A shared
administrator password or an unauthenticated worker endpoint would let any host inject samples or claim
targets.
**Decision:** Each remote worker gets its own credential (a per-worker token or mTLS). A worker may
claim leases only for targets assigned to it; it cannot read rules, users or settings. The v2
implementation ships the local worker and the schema/lease boundaries; the enrollment UI and transport
are a later stage.
**Consequences:** The schema and lease API must carry a worker identity from the start. Introducing
remote workers later does not require rewriting `probe_samples` or `target_states`, but it does require
a token lifecycle and an operator approval step.

## ADR-025: UDP is strict reply-expected for v2
**Status:** Accepted (12 December 2026) - implemented in TASK-066
**Context:** UDP has no handshake. A send-only "success" reports a target as up even when nothing is
listening, while requiring a reply reports a quiet but healthy service as down. The design left this
open; alerting needs one deterministic rule before the evaluator is built.
**Decision:** The first implementation sends one bounded datagram and requires a reply before
`timeout_ms`. Silence is a timeout; an ICMP port-unreachable/reset is an error. A later per-target
"reply expected" option can add send-only mode without changing the schema or the worker.
**Consequences:** UDP targets must be configured only for services that answer (DNS, NTP, echo, or a
known responder). Operators must not add a UDP port merely because the host is expected to be up. The
strict rule is exposed by the target API/UI; a send-only option remains deferred.

## ADR-026: Path diagnostics use separate trace tables
**Status:** Accepted (12 December 2026) - design gate; implementation TASK-071/072
**Context:** MTR runs have per-hop statistics and PMTUD has per-size results. Storing them in
`probe_samples` would mix diagnostic payloads with the high-frequency ping stream and make both
retention and queries worse.
**Decision:** Add `trace_runs`, `trace_hops` and `diagnostic_jobs` in migration `0004`. Raw ping data
and rollups are unchanged. Trace history is retained 90 days and never feeds the normal uptime metric.
**Consequences:** Diagnostics are queryable without bloating `probe_samples`; the UI must join a run
to its hops, and retention needs a separate path.

## ADR-027: Interactive and scheduled path work use separate bounded pools
**Status:** Accepted (12 December 2026) - design gate
**Context:** A 30-hop MTR can run for tens of seconds. Letting it share the high-frequency ping queue
would delay monitoring and let a person create a probe storm.
**Decision:** Scheduled path watchers and interactive diagnostics have separate concurrency budgets.
Per-target concurrency is one across both. Interactive runs have a 15 s deadline (PMTUD 30 s), a
50-job queue and a per-session/per-target rate limit. The API never opens raw sockets; the worker does.
**Consequences:** Interactive diagnostics may be refused with 429 rather than queued forever. A worker
failure affects diagnostics before it affects ping monitoring.

## ADR-028: Hop loss is reported with a rate-limit heuristic, never hidden
**Status:** Accepted (12 December 2026) - design gate
**Context:** Routers commonly rate-limit TTL-expired/ICMP error generation. A lossy hop can be followed
by a clean hop, which is evidence of control-plane policing rather than a forwarding problem.
**Decision:** Store raw `sent`/`recv`/loss at every hop. Add `probable_rate_limit` when a lossy hop is
followed by a clean next hop/destination; label it in the UI as apparent loss. Do not suppress the
raw values or alert solely on the hop loss.
**Consequences:** Operants can distinguish congestion from control-plane limits. The heuristic can be
wrong, so the label is explicit and the raw counters remain available.

## ADR-029: ASN/reverse-DNS enrichment is best effort and private by default
**Status:** Accepted (12 December 2026) - design gate
**Context:** Teams need to know whether a hop is LAN, ISP, transit or cloud, but external DNS/ASN
queries leak path addresses and may be unavailable on air-gapped networks.
**Decision:** Reverse DNS uses the system resolver. ASN uses Team Cymru DNS only for public addresses;
private/loopback/link-local addresses are labelled locally. Both are cached and time-bounded. ASN
lookup is disabled with `PINGMONITOR_ASN_LOOKUP=0` and never fails a trace.
**Consequences:** Enrichment fields may be null. Deployments can keep all path data local; ASN data
is informational, never an alert input.

## ADR-030: Auto-trace is deduplicated and persisted through diagnostic jobs
**Status:** Accepted (12 December 2026) - design gate
**Context:** A core outage can make hundreds of leaves unhealthy at once. Enqueueing a trace per
incident would turn a network failure into a probe storm.
**Decision:** Anomaly detection enqueues at most one `auto_rule` MTR per target per 10-minute cooldown.
The cooldown is derived from persisted `diagnostic_jobs` (not only memory), and active jobs are
deduplicated. Upstream-down/maintenance suppression is applied before enqueueing. Jobs carry
`incident_id` and `triggered_by='auto_rule'`; traces link back through the job.
**Consequences:** A persistent core failure produces one path snapshot per target per cooldown, not a
storm. Auto evidence can be missing for a suppressed leaf by design.

## ADR-031: MTU search is bounded and classification is explicit
**Status:** Accepted (12 December 2026) - design gate
**Context:** A linear 576..1500 sweep is wasteful and slow. A binary search without endpoint checks can
claim an MTU when the target is simply unreachable. ICMP errors and silent drops have different
meaning.
**Decision:** Probe max DF first, then binary/step search with at most 10 DF probes, 1-byte tolerance,
and a final low-bound verification. Classify clear/path-mtu-found/mtu-blackhole/unreachable. IPv4
header overhead is 28 bytes; IPv6 uses 48 and is explicitly rejected until IPv6 probes exist.
**Consequences:** A run is bounded and explainable. Silent timeouts are labelled as a possible
blackhole rather than proof of one.

## ADR-032: ICMP filtering falls back to TCP/DNS evidence, not a false Down
**Status:** Accepted (12 December 2026) - design gate
**Context:** Firewalls often drop ICMP echo and Time Exceeded while the service is healthy. Reporting
the host as dead is wrong; silently substituting TCP would hide the ICMP filtering.
**Decision:** Keep the ICMP MTR result, then on 100% silent ICMP attempt at most three TCP handshakes
(target port first, then 443/80/22) and one DNS lookup. Record the fallback evidence alongside, never
in place of, the ICMP counters. The simple Ping/Traceroute tools stay explicitly ICMP.
**Consequences:** A filtered target can be shown as ICMP-filtered but service-reachable. The extra
work is bounded and only runs on total ICMP silence.

## ADR-033: Trigger profiles are defaults; per-target overrides win
**Status:** Accepted (12 December 2026) - design gate
**Context:** A 3% loss threshold is correct for a LAN but noisy for cellular. Global rule edits for
one link are error-prone and make audits hard.
**Decision:** Store `targets.auto_trace_profile` (`default|clean|noisy`) and
`targets.alert_overrides_json` keyed by metric. Profiles supply defaults only where an override is
absent; the evaluator applies valid overrides and ignores unknown keys. Minimum sample floors and
cooldowns still apply.
**Consequences:** A specialist can tune one target without editing global rules. Overrides are
auditable in the target row; invalid JSON never disables alerting.

## ADR-034: Silent hops are data, not trace terminators
**Status:** Accepted (12 December 2026) - design gate
**Context:** A firewall may drop Time Exceeded for one hop while later hops answer. Aborting there
loses the destination evidence; treating the hop as a packet-loss event creates false alerts.
**Decision:** Persist a silent TTL as a timeout hop (`*`, sent/received counters) and continue to the
next TTL. Only an unrecoverable local capability error aborts. PMTU silent timeouts are compared with
non-DF/small DF probes and classified blackhole/filtered rather than unreachable.
**Consequences:** Path tables can contain `*` hops. The destination is still probed; classification
requires the comparison probes.

## ADR-035: One canonical incident per deterministic dedup key
**Status:** Accepted (13 December 2026) - design gate
**Context:** Multiple rules/workers/downstreams can describe one fault. Opening a row per evaluation
creates duplicate pages and scattered evidence.
**Decision:** `alert_incidents.dedup_key` is `{rule}:{target}:{worker}` for worker-specific faults or
`{rule}:{target}:all` for consensus. A partial unique index permits one open incident per key.
Matching evaluations update `last_seen_at`, `last_value`, `peak_value` and `sample_count`.
**Consequences:** Groups of related incidents remain distinct rule evidence but share a group view;
a resolved key can be reused by a new occurrence.

## ADR-036: Suppression is an attribute, not a deletion
**Status:** Accepted (13 December 2026) - design gate
**Context:** Suppressing a downstream incident by not opening it loses its history and makes recovery
ambiguous.
**Decision:** Open the child but set `suppressed`, `suppressed_by` and `parent_incident_id`; emit only
info-level notifications. Re-evaluate suppression each cycle.
**Consequences:** Post-mortems retain every affected target, while a core incident does not page for
dozens of leaves.

## ADR-037: Escalation pauses on acknowledgement and is driven by durable timers
**Status:** Accepted (13 December 2026) - design gate
**Context:** Escalation in memory or on every evaluation can page repeatedly or reset on restart.
**Decision:** Persist `escalation_tier`/`next_escalation_at`; a scheduled service advances tiers only
for firing, unacknowledged incidents. Acknowledgement clears the timer. Default tiers are 0/10/25 min
critical and 0/15/30 warning; maintenance suppresses.
**Consequences:** Restart-safe escalation. On-call rotation and re-escalation SLA are later policy
extensions, not lifecycle changes.

## ADR-038: Notifications are an outbox, separate from incident truth
**Status:** Accepted (13 December 2026) - design gate
**Context:** SMTP/chat/SMS failures must not roll back alert evaluation, and notification payloads
must be inspectable for audit.
**Decision:** Persist `notification_outbox` rows with channel, urgency, dedup key and the high-signal
payload. Incident state changes never depend on transport success. Stage 1 exposes read/ack APIs;
delivery adapters are added later.
**Consequences:** No page can be silently lost without an outbox row. Until adapters exist, operators
can inspect the outbox but external delivery is not automatic.

---

## Network lookup tools (ADR-039 to ADR-047)

These decisions govern the network lookup tools in `LOOKUP-TOOLS.md`. **Status: Accepted**
(18 December 2026) and implemented in v1.8.0.

## ADR-039: External lookups are opt-in, best-effort and bounded

**Status:** Proposed (18 December 2026) — design gate
**Context:** Three of the seven proposed tools send data to third parties. The product is documented to
install and monitor with no internet (`TEST_PLAN.md` INS-02), runs as `LocalService` on a trusted LAN,
and `SECURITY.md` limits what may reach the network. A third-party outage must never stop pinging.
**Decision:** `PINGMONITOR_EXTERNAL_LOOKUPS=0` is the master default; per-source flags control RDAP,
geolocation, OUI, SNTP, BGP and remote port scans. External tools return an explicit `422` when disabled.
Every request has a 5 s timeout, an 8 s composite budget, a 64 KiB response cap and a rate limit, and
returns a partial result with per-source errors rather than failing the whole tool. The installer adds no
outbound firewall rules implicitly.
**Consequences:** A fresh install shows "disabled" for external tools, which the UI must explain. An
air-gapped install stays fully valid, and a slow or down provider cannot cascade into monitoring.

## ADR-040: Registration data uses RDAP with a bounded port-43 fallback

**Status:** Proposed (18 December 2026) — design gate
**Context:** WHOIS (port 43) has no standard discovery or response format. RDAP is structured JSON over
HTTPS and IANA publishes bootstrap files for domains, IPs and ASNs, but some registries and ccTLDs still
have no RDAP service, and a few bootstrap URLs are plain HTTP.
**Decision:** Use IANA bootstrap discovery, guarded by a bundled snapshot and a daily refresh cap, then
query RDAP first. If RDAP is unavailable or disabled, fall back to one bounded port-43 query in the shape
already used by `network/path_enrich.py`. Redirects are capped and re-validated; registrant fields that
are redacted are shown as redacted, never inferred.
**Consequences:** Most lookups get structured data; coverage is not universal. A registry outage yields a
marked partial result, and the bundled snapshot needs an explicit update task.

## ADR-041: Geolocation is bundled offline data with attribution

**Status:** Proposed (18 December 2026) — design gate
**Context:** Online geolocation APIs need egress, keys and rate limits, and disclose the queried address.
MaxMind GeoLite2 is free but needs an account, a licence key at download and CC BY-SA 4.0 attribution;
DB-IP City Lite offers a keyless CC BY-SA 4.0 alternative. The installed product has no guaranteed internet.
**Decision:** Resolve geolocation from a bundled City/ASN database fetched and SHA-256-verified at build
time, with attribution shown in the UI and release notes. Any online geolocation API is an optional,
explicitly keyed fallback, never the default. Private, loopback, link-local and reserved addresses are
classified locally and are never sent to a provider. A new Python reader dependency requires separate
approval before implementation.
**Consequences:** The installer grows by tens of MB and the data needs an update path; location accuracy
is that of the chosen free dataset, not a paid feed. No address from a private network leaves the machine.

## ADR-042: MAC Lookup uses bundled IEEE OUI data with longest-prefix matching

**Status:** Proposed (18 December 2026) — design gate
**Context:** Vendors are assigned MA-L (24-bit), MA-M (28-bit) and MA-S (36-bit) prefixes. Looking up only
the first three bytes gives wrong answers for smaller blocks, and locally administered addresses have no
registered vendor.
**Decision:** Parse the public IEEE OUI registries at build time into a read-only lookup file and resolve
by longest prefix match. Label locally administered and unknown addresses explicitly. IP-to-MAC from the
Windows ARP cache is a separate later feature, not part of this decision.
**Consequences:** No network call or dependency is needed at runtime; the registry needs periodic refresh
and the data file ships inside the installer.

## ADR-043: MX Lookup uses a minimal in-process DNS client

**Status:** Proposed (18 December 2026) — design gate
**Context:** The system-resolver helper used by the `nslookup` tool only returns A records. Running
`nslookup.exe` would break the no-shell rule, and adding `dnspython` would need approval.
**Decision:** Build a bounded DNS RR client: QTYPE MX over UDP with TCP fallback on truncation, random ID,
question/ID validation, a 20-record cap, TTL-based caching and a 3 s timeout. Use the system resolver by
default, overridable by `PINGMONITOR_DNS_RESOLVER`.
**Consequences:** No new dependency and no shell; the client must be tested against malformed and truncated
replies, and cannot support every resolver feature of a full library.

## ADR-044: SNTP Lookup is a one-shot read-only query

**Status:** Proposed (18 December 2026) — design gate
**Context:** Operators need to check time synchronisation, but a tool that sets the clock would be a
dangerous privilege for a LAN dashboard. Public NTP pools conflict with the air-gap guarantee.
**Decision:** Send a single 48-byte SNTPv4 request (RFC 4330/5905) to an operator-configured server on
UDP/123, report offset, delay, jitter and stratum, and never call any system clock-setting API. An empty
`PINGMONITOR_SNTP_SERVER` disables the tool; an internal server is the expected configuration.
**Consequences:** The tool is diagnostic only; it cannot repair a clock. Firewall egress and server choice
are the operator's responsibility.

## ADR-045: Port Scanner is TCP-connect only, local by default and audited

**Status:** Proposed (18 December 2026) — design gate
**Context:** Active scanning is a safety and authorisation concern. Raw sockets are excluded by ADR-005
and the path-diagnostics non-goals, and unprivileged TCP connect already exists in `network/tcp.py`.
**Decision:** Scan a bounded preset or explicit port list (≤100) with TCP connect, short timeout, bounded
concurrency and a 15 s deadline. Targets are restricted to loopback, RFC1918 and link-local unless
`PINGMONITOR_PORT_SCAN_REMOTE=1`. No SYN, UDP, banner grabbing or service-version detection. Every run is
audited with target, ports and client key, and the UI states that scanning is for authorised hosts only.
**Consequences:** The tool cannot perform stealth scans and cannot be pointed at the internet by accident;
it still needs care because it generates real connections, and the preset list needs operator review.

## ADR-046: BGP data is structured; HE.net graphs are links, not scraped content

**Status:** Proposed (18 December 2026) — design gate. Supersedes the PRD Path Diagnostics non-goal
"BGP looking-glass integration" when approved.
**Context:** `bgp.he.net/AS{asn}` offers the requested ASN info, graph, prefix, peer and Whois tabs, but
has no official API, renders much of the data client-side, and would require brittle HTML scraping and
sanitising untrusted markup. The RouteViews API provides structured JSON prefixes, peers and RPKI with a
1 req/s guest limit, but no ASN name/country, graphs or WHOIS; RDAP supplies those registration fields.
**Decision:** Source Prefix v4/v6 and Peer v4/v6 from RouteViews, ASN Information and Whois from RDAP, and
present Graph v4/v6 as validated links that open HE.net in the browser on user action. Never scrape or
embed HE.net HTML/assets, and never point the app at a scraping adapter by default.
**Consequences:** The tool has a stable, structured contract and degrades offline; graphs require an
explicit external visit and internet access. If in-app graphs are required later, that is a new ADR with
its own scraping/maintenance cost. This reverses a recorded PRD non-goal and needs owner approval.

## ADR-047: Lookup results reuse the live tool channel with no new tables

**Status:** Proposed (18 December 2026) — design gate
**Context:** The existing tools already solve bounded execution, session protection, audit, `429` back
pressure and searchable result tables. Adding a second result path would duplicate that logic and the
live channel already reaches exactly the session-protected pages that may run tools.
**Decision:** Implement the seven lookups as more runners in `services/tools.py` with `202 {run_id}`,
`started`/`result`/`finished` events on `WS /api/live`, a complete structured result in the `finished`
event, and no database writes. Only derived caches (bootstrap, RDAP, DNS TTL) are kept in memory.
**Consequences:** The UI and back-pressure behaviour stay consistent, and no migration is needed. A client
that reconnects mid-run relies on the final event rather than a durable result store; a later phase may add
a bounded result cache if that proves necessary.

---

## ADR-048: HTTPS by default with auto-generated local TLS certificate
**Status:** Accepted (18 December 2026). Supersedes ADR-010.
**Context:** Serving passwords, session cookies and monitoring data over plain HTTP exposes credentials
on the local network. Requiring every operator to provision certificates manually would complicate setup.
**Decision:** Serve the dashboard and WebSocket (`wss://`) over HTTPS by default (`PINGMONITOR_TLS=1`)
on the configured port (`59698`). Operators may supply PEM paths via `PINGMONITOR_SSL_CERTFILE` and
`PINGMONITOR_SSL_KEYFILE`; when absent, PulseMonitor automatically generates a 2048-bit RSA self-signed
X.509 certificate under `%ProgramData%\PulseMonitor\certs` (with SANs for `localhost`, `127.0.0.1`, `::1`,
the Windows machine hostname/FQDN, and the configured listen IP) using built-in Windows `.NET`
cryptography with zero extra Python dependencies. Session cookies set `Secure` when TLS is active, and
`RequestGuardMiddleware` adds `Strict-Transport-Security` over HTTPS. Setting `PINGMONITOR_TLS=0` disables
TLS for local tests or reverse-proxy setups.
**Consequences:** Traffic, passwords and session cookies are encrypted in transit. Browsers show a first-time
self-signed certificate warning unless the operator installs a trusted cert via `PINGMONITOR_SSL_CERTFILE`
and `PINGMONITOR_SSL_KEYFILE` or trusts the generated certificate.

## ADR-049: Topbar Monitoring Engine toggle
**Status:** Accepted (18 December 2026)
**Context:** Operators need a one-click control in the top bar to start and stop background monitoring.
Stopping the Windows service itself from the web UI would terminate the web server and make it impossible
to start monitoring again from the browser.
**Decision:** Expose session-protected `GET /api/monitoring/status`, `POST /api/monitoring/start` and
`POST /api/monitoring/stop` endpoints that start and stop `EngineRunner` while keeping the FastAPI
server, authentication, live WebSocket and on-demand tools running. Replace the passive top-bar Live
indicator with an interactive toggle button showing the engine/live state and switching monitoring on or
off, with every transition audited.
**Consequences:** Operators can pause and resume all background monitoring directly from the top bar
without losing access to the web console. `/healthz` reports the actual engine state (`degraded` while
monitoring is stopped).

## ADR-050: Open inbound web port across all Windows Firewall profiles
**Status:** Accepted (18 December 2026)
**Context:** When installing PulseMonitor with a non-loopback listen address (`0.0.0.0` or a LAN IP), the
installer previously added an inbound firewall rule with `profile=domain,private`. On Windows 10/11,
many Wi-Fi and Ethernet adapters default to the `Public` network category, so same-network peers were
blocked until the user disabled Windows Firewall or changed the adapter category.
**Decision:** In `installer/scripts/install-service.ps1`, keep skipping the firewall rule for loopback-only
installs (`127.0.0.1`), and for LAN/all-interface installs open only inbound TCP on the configured web
port with `profile=any` (`Domain`, `Private`, `Public`).
**Consequences:** Devices on the same network can reach the HTTPS dashboard immediately after
installation without disabling Windows Firewall, while only the configured web port is exposed and
loopback-only installs remain closed.

## ADR-051: IPinfo.io Lite + Free JSON enrichment for IP Lookup with DPAPI token storage
**Status:** Accepted (18 December 2026)
**Context:** Offline `geoip.tsv` is absent in minimal installs and RDAP allocations frequently omit
city/region or granular ASN names. Operators need reliable ASN, AS domain, country, continent, city,
region, coordinates and timezone results in IP Lookup without compromising air-gapped defaults or
committing API tokens in plain text.
**Decision:** Add `app/network/lookup/ipinfo.py` querying `https://ipinfo.io/{ip}/json` (Free plan)
and, when an API token is configured, `https://api.ipinfo.io/lite/{ip}` (IPinfo Lite via Bearer
token) under the `ipinfo` source gated by `PINGMONITOR_EXTERNAL_LOOKUPS`. Store operator-supplied
tokens encrypted with Windows machine-scope DPAPI in `%ProgramData%\PulseMonitor\config\ipinfo.json`
(or `PINGMONITOR_IPINFO_TOKEN`), merge IPinfo fields into `IpLookupRunner` alongside RDAP and local
GeoIP, and never send private/loopback/reserved addresses off the machine.
**Consequences:** Public IP lookups display complete geolocation and ASN metadata when external
lookups are enabled, partial failures degrade cleanly to whichever source succeeded, and API tokens
are never exposed back in `GET /api/settings` or audit logs.

## ADR-052: Explicit host-to-target identity mapping
**Status:** Accepted (27 December 2026). Supersedes ADR-020.
**Context:** Preserving host IDs as target IDs is unsafe when a database already contains independently
created targets or colliding identity values. Replacing the physical `hosts` table with a view would
also break stable host IDs used by the compatibility API and legacy history.
**Decision:** `targets` is canonical for monitor configuration. A nullable, unique `targets.legacy_host_id`
explicitly links each compatible host to its target; target and host IDs are not assumed equal.
Migration `0009` links an existing compatible ICMP target or creates one. Keep the physical `hosts`
table as the stable compatibility/history identity, synchronizing its legacy metadata from the linked
target. `/api/hosts` preserves host IDs and behavior while reading and writing the linked target
configuration. The target runner publishes linked-target state to the Console and public view; the
legacy runner remains available for compatibility/shadow telemetry until `PINGMONITOR_V2_RUNTIME=1`
disables it. Retirement archives legacy telemetry/event tables only and never drops `hosts`.
**Consequences:** Backfill, parity checks and history queries must join through `legacy_host_id`.
Target IDs may differ from host IDs, and standalone targets remain separate from Console hosts. Legacy
telemetry can be retired only after mapping, backfill and shadow checks pass.
