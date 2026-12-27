# Test Plan

This defines what **working** means for PulseMonitor. Tick a box only after seeing the expected result.

**Type:** `Auto` runs in automated tests. `Manual` needs a person, usually on a Windows machine.

**Status:** the 1.1.0 run is recorded in `docs/QA-REPORT-1.1.0.md`. The automated coverage that exists
is listed at the end of this file; a box stays empty until the test has actually been run for that
release.

## Test Setup

- Clean virtual machines: Windows 10, Windows 11 and Windows Server 2019 or later.
- A few reachable hosts, one unused address and one invalid hostname.
- A host you can disconnect, or block with a firewall rule.
- A fake pinger for automated state tests and load tests.
- Sample CSV and TSV files: valid, duplicate, invalid, empty, non-English names.

## 1. Installation and Startup

| Done | ID | Test | Expected result | Type |
|---|---|---|---|---|
| [ ] | INS-01 | Install on a clean machine | Succeeds in under 10 minutes with no manual database or package setup | Manual |
| [ ] | INS-02 | Install with no internet | Succeeds | Manual |
| [ ] | INS-03 | Leave IP blank | UI opens on `localhost` and on the machine's IP from another computer | Manual |
| [ ] | INS-04 | Enter a specific IP | UI opens on that address and `localhost` only | Manual |
| [ ] | INS-05 | Enter an invalid IP or port | Installer shows an error and does not continue | Manual |
| [ ] | INS-06 | Leave port as default, then try a custom port | UI opens on 59698, then on the custom port | Manual |
| [ ] | INS-07 | Choose a port already in use | Installer reports it | Manual |
| [ ] | INS-08 | Restart Windows, do not sign in, wait 5 minutes | Ping results exist for that period | Manual |
| [ ] | INS-09 | Stop a service process | Windows restarts it | Manual |
| [ ] | INS-10 | Upgrade over an older version | Hosts, history and settings remain; a backup exists | Manual |
| [ ] | INS-11 | Uninstall, keeping data, then reinstall | Data returns | Manual |
| [ ] | INS-12 | Uninstall, removing data | No services, files or firewall rule remain | Manual |

## 2. Authentication

| Done | ID | Test | Expected result | Type |
|---|---|---|---|---|
| [ ] | AUTH-01 | Sign in with correct password | Dashboard opens | Auto |
| [ ] | AUTH-02 | Sign in with wrong password | Error shown, no access | Auto |
| [ ] | AUTH-03 | Open any page, API or WebSocket signed out | Redirected or refused | Auto |
| [ ] | AUTH-04 | Sign out, then use the old session | Refused | Auto |
| [ ] | AUTH-05 | Fail sign-in repeatedly | Attempts are slowed down | Auto |
| [ ] | AUTH-06 | Reset the password on the host machine | New password works, old one fails | Manual |

## 3. Host Management and Import

| Done | ID | Test | Expected result | Type |
|---|---|---|---|---|
| [ ] | HOST-01 | Add a host by IP and by hostname | Monitoring starts within one interval | Auto |
| [ ] | HOST-02 | Add an invalid or duplicate address | Rejected with a clear message | Auto |
| [ ] | HOST-03 | Edit a host's address | New address is pinged, no restart needed | Auto |
| [ ] | HOST-04 | Remove a host | Confirmation names it; pinging stops | Auto |
| [ ] | HOST-05 | Pause, then resume | No pings while paused; no Down event | Auto |
| [ ] | IMP-01 | Import 100 valid hosts from CSV, and from TSV | All 100 added in one step | Auto |
| [ ] | IMP-02 | Import a file with duplicate and invalid rows | Preview marks each; only valid rows are added | Auto |
| [ ] | IMP-03 | Import an empty or non-CSV file | Clear error, nothing added | Auto |
| [ ] | IMP-04 | Import non-English names | Names display correctly | Auto |
| [ ] | IMP-05 | Download the sample file and import it | Imports without errors | Auto |

## 4. Monitoring, Statistics and Log

| Done | ID | Test | Expected result | Type |
|---|---|---|---|---|
| [ ] | MON-01 | Watch a reachable host | Up, with latency close to `ping.exe` | Manual |
| [ ] | MON-02 | Disconnect a host | Shows Down within 15 seconds | Manual |
| [ ] | MON-03 | Reconnect it | Shows Up within one interval | Manual |
| [ ] | MON-04 | Lose one or two pings, then reply | Stays Up, no event; loss is counted | Auto |
| [ ] | MON-05 | Use a hostname that does not resolve | Shows Down with the reason | Auto |
| [ ] | MON-06 | Send 100 pings, receive 95 | TX 100, RX 95, success 95%, loss 5% | Auto |
| [ ] | MON-07 | View a host with no data or no replies | Shows `—`, never `0 ms` | Auto |
| [ ] | MON-08 | Check min, average and max against known results | Values match for each time range | Auto |
| [ ] | MON-09 | Cause high latency or loss | Shows Warning | Auto |
| [ ] | LOG-01 | Take a host down for 2 minutes | Log shows down time, recovery time and duration | Manual |
| [ ] | LOG-02 | Filter by host, status and date | Only matching events | Auto |
| [ ] | LOG-03 | Restart the service while a host is down | No duplicate Down event | Auto |
| [ ] | LOG-04 | Run retention cleanup with old test data | Only expired data is removed | Auto |

## 5. Network Tools

| Done | ID | Test | Expected result | Type |
|---|---|---|---|---|
| [ ] | TOOL-01 | Ping a host from the Tools page | Results appear one by one with a summary | Manual |
| [ ] | TOOL-02 | Traceroute to a remote host | Hops match `tracert` in general; silent hops show `*` or `—` | Manual |
| [ ] | TOOL-03 | Filter and search results | Only matching rows | Auto |
| [ ] | TOOL-04 | Enter text such as `8.8.8.8 & whoami` | Rejected, nothing executed | Auto |

## 6. Interface

| Done | ID | Test | Expected result | Type |
|---|---|---|---|---|
| [ ] | UI-01 | Test at 375px, 768px and 1440px | No overlap or page-level sideways scrolling | Auto |
| [ ] | UI-02 | Watch the live table | Updates without refresh; rows do not jump | Manual |
| [ ] | UI-03 | Stop the service with the page open | "Connection lost" banner; reconnects after restart | Manual |
| [ ] | UI-04 | Check loading, empty, no-results and error states | Each matches DESIGN.md | Manual |
| [ ] | UI-05 | Use every screen by keyboard only | All actions reachable, focus visible | Manual |
| [ ] | UI-06 | Check current Edge and Chrome | Both work | Manual |

## 7. Load, Resilience and Security

| Done | ID | Test | Expected result | Type |
|---|---|---|---|---|
| [ ] | LOAD-01 | 500 hosts at 5 seconds for 24 hours | No missed cycles, no steady memory growth | Manual |
| [ ] | REL-01 | Run `backend/scripts/soak_500.py --duration-seconds 86400` | Reports 500 targets/devices and bounded RSS growth | Auto/Load |
| [ ] | REL-02 | Windows clean install matrix: 10, 11 and Server | Install, upgrade, uninstall and service restart pass | Manual |
| [ ] | LOAD-02 | Make most of the 500 hosts unreachable | Interval and 15-second detection still met | Auto |
| [ ] | RES-01 | Stop the database for 5 minutes | Pinging continues; buffered data is saved or loss is logged | Manual |
| [ ] | RES-02 | Disconnect the monitoring machine's network, then restore | Service stays running and recovers | Manual |
| [ ] | SEC-01 | Connect to the database from another computer | Refused | Manual |
| [ ] | SEC-02 | Search logs and config for passwords | None in plain text | Manual |
| [ ] | SEC-03 | Import a host name containing script or formula text | Shown as plain text, not executed | Auto |
| [ ] | SEC-04 | Send requests with a foreign `Origin` or `Host` header | Refused | Auto |
| [ ] | SEC-05 | Upload a file over the size or row limit | Rejected with a clear message | Auto |
| [ ] | SEC-06 | As a standard Windows user, change program, config or data files | Access denied | Manual |
| [ ] | SEC-07 | Run dependency audits | No unresolved high or critical findings | Auto |

## 8. Version 2 Probe Telemetry and Alerts (schema landed, runtime not implemented)

These cases define acceptance for the design in `PROBE-TELEMETRY-AND-ALERTING.md`. The migration/schema
tests (`tests/test_migration_0002.py`), the backfill tests (`tests/test_backfill.py`), the
scheduler/worker/lease tests (`tests/monitor/test_probe_scheduler.py`,
`tests/monitor/test_probe_worker.py`, `tests/test_lease_repository.py`), the protocol tests
(`tests/network/test_probes.py`, `tests/network/test_transport_probes.py`, `tests/test_target_repository.py`)
and the ingestion/rollup tests (`tests/test_ingest.py`), alert tests
(`tests/test_alerts.py`, `tests/monitor/test_alert_metrics.py`), v2 API tests
(`tests/test_api_targets.py`), maintenance tests (`tests/test_maintenance.py`) and shadow/retirement
tests (`tests/test_shadow_retirement.py`) exist; the 24-hour soak and UI cases remain pending.

| Done | ID | Test | Expected result | Type |
|---|---|---|---|---|
| [ ] | SAMP-01 | Insert a probe with `status=0` and no `rtt_us` | Refused by the check constraint | Auto |
| [ ] | SAMP-02 | Ingest the same batch twice | No duplicate sample; rollups unchanged | Auto |
| [ ] | SAMP-03 | Complete a 1-minute bucket with mixed ok/timeouts | sent/ok/loss, min/avg/p95/p99/max, jitter and max streak are exact | Auto |
| [ ] | SAMP-04 | Deliver a late sample for a closed minute | That bucket is recomputed exactly once | Auto |
| [ ] | SAMP-05 | Close an hour | 1-hour bucket is exact from raw and sealed; no later rewrite | Auto |
| [ ] | SAMP-06 | Drop a raw day before its rollup exists | Retention refuses | Auto |
| [ ] | SCHED-01 | Two workers try the same target | Only the lease holder probes; the other skips | Auto |
| [ ] | SCHED-02 | Kill a worker mid-lease | Lease expires; another worker takes over | Auto |
| [ ] | SCHED-03 | 500 due targets with one slow timeout | No head-of-line delay; concurrency cap respected | Load |
| [ ] | ING-01 | Stop PostgreSQL for 5 minutes | Probing continues; buffer flushes or drop counter increments visibly | Manual |
| [ ] | ALERT-01 | Four consecutive timeouts | No Down incident | Auto |
| [ ] | ALERT-02 | Fifth consecutive timeout | Exactly one Down incident opens; `opened_at` is the window time | Auto |
| [ ] | ALERT-03 | One reply after Down | Incident stays firing | Auto |
| [ ] | ALERT-04 | Five replies over 30 s after Down | Incident resolves once after the clear window | Auto |
| [ ] | ALERT-05 | 95 % loss over 30 s with 10 samples | Down fires via the alternative branch | Auto |
| [ ] | ALERT-06 | 95 % loss over 30 s with 9 samples | No Down; minimum samples enforced | Auto |
| [ ] | ALERT-07 | 6 % loss for 2 minutes | One Warning; no Critical | Auto |
| [ ] | ALERT-08 | 25 % loss for 2 minutes | One Critical; no duplicate incidents | Auto |
| [ ] | ALERT-09 | p95 above baseline for 3 minutes | One latency incident; clears only after the clear window | Auto |
| [ ] | ALERT-10 | Jitter above 30 ms for 2 minutes | One jitter incident | Auto |
| [ ] | ALERT-11 | Six up/down transitions in an hour | One flapping incident | Auto |
| [ ] | ALERT-12 | Upstream dependency already Down | Downstream incident is suppressed with `suppressed_by` | Auto |
| [ ] | ALERT-13 | Active maintenance window | New incidents suppressed; existing marked suppressed | Auto |
| [ ] | ALERT-14 | Restart the evaluator mid-hysteresis | Timers and firing incident survive; no duplicate | Auto |
| [ ] | MIG-01 | Replay 1.1.x data into the new schema | Row counts, status mapping and RTT conversion match | Manual |
| [ ] | MIG-02 | Run legacy and target runners in parallel in shadow mode | Each writes only its own telemetry tables; linked-host state and incident decisions are compared | Manual |
| [ ] | UI-10 | Target with high loss but replies | Shows **Degraded**, not **Down**; public page shows the same state | Auto |
| [ ] | UI-11 | Open Alerts page with firing/resolved incidents | State, target, rule, start, end and peak are shown; resolved is distinguishable | Auto |
| [ ] | UI-12 | 7-day chart | Served from rollups in under 300 ms | Manual |

## Release Criteria

- Every test passes, or the failure is recorded in `MEMORY.md` and accepted by the owner.
- No known data loss or security failure.
- All automated tests, lint and type checks pass.
- Installation tests pass on all supported Windows versions.

## Added in 1.1.0

These cover the defects found after 1.0.2. `Auto` unless marked.

| ID | Test | Expected result | Where |
|---|---|---|---|
| INS-13 | Enter an address the machine does not own | The wizard refuses it | Manual |
| INS-14 | Upgrade from 1.0.2 | The dump exists in `backup` and the data survives | Manual |
| INS-15 | Force the database step to fail | Setup stops, removes the service and rolls back | Manual |
| INS-16 | Uninstall and dismiss the keep-data dialog | The data is kept | Manual |
| SEC-08 | Send `Host: evil.example` and a foreign `Origin` | `400` and `403` | Auto: `tests/test_http_guard.py` |
| SEC-09 | Request `/api/docs` on an installed copy | `404` | Auto: `tests/test_http_guard.py` |
| SEC-10 | Sign in, change a host, run a tool | An audit line with time and client address, no secret | Auto: audit assertions |
| SEC-11 | Upload 2,001 rows | Refused with a clear message | Auto: `tests/test_importing.py` |
| SEC-12 | Set a 0.5-second interval | `422` | Auto: `tests/test_settings_validation.py` |
| MON-10 | Delete a host while it is being pinged | Later flushes still succeed | Auto: `tests/monitor/test_writer.py` |
| MON-11 | Start with the database down | Dashboard serves; `/healthz` is `degraded`; engine retries | Auto/Manual |
| LOG-05 | Choose a date range in the log | The request carries `start` | Auto: `src/features/logs/LogsPage.test.tsx` |
| UI-07 | Take a host down with the dashboard open | An `aria-live` region announces it | Auto: dashboard test |
| UI-08 | Expire the session | The page returns to the login form | Auto: `SessionExpiryGuard.test.tsx` |
| UI-09 | Watch a host that drops packets but answers | Warning, not Up | Auto: dashboard test |
| TOOL-05 | Start a fifth tool run | `429` until one finishes | Auto: `tests/test_tools.py` |

`Auto` means the test exists and passes in CI. The `Manual` rows are the clean-VM checks in
`docs/RELEASING.md`.

## 9. Path Diagnostics (planned)

Acceptance cases from `PATH-DIAGNOSTICS.md`:

- `PATH-01` ICMP MTR returns per-hop sent/received/loss/RTT/jitter and a path hash.
- `PATH-02` A lossy hop followed by a clean hop is flagged probable control-plane rate limit; raw loss
  remains visible.
- `PATH-03` UDP and TCP-SYN modes either return hop evidence or an explicit capability error; no hang.
- `PATH-04` ECMP responders are retained; a changed path hash is visible across runs.
- `PATH-05` PMTUD distinguishes fragmentation-needed from a timeout blackhole and flags
  1200-ok/1500-fail.
- `PATH-06` TCP SYN-to-SYN-ACK timing is separate from ICMP and distinguishes refused/timeout.
- `PATH-07` Reverse DNS/ASN failures leave null fields and do not fail a run.
- `PATH-08` Per-target/per-worker limits, queue cap, deadlines and cancellation hold.
- `PATH-09` Auto-capture creates one MTR per incident window and links it to the incident.
- `PATH-10` Existing ping/tools behaviour is unchanged when path diagnostics are disabled.
- `PATH-11` Auto-capture respects the 10-minute cooldown, active-job deduplication and upstream/
  maintenance suppression.
- `PATH-12` MTU search probes the max endpoint, converges in ≤10 probes, verifies the low bound and
  classifies clear/path-mtu-found/blackhole/unreachable.
- `PATH-13` IPv6 PMTUD is rejected explicitly rather than using IPv4 header overhead.
- `PATH-14` ICMP 100% loss falls back to TCP/DNS within the 15 s budget and records the fallback.
- `PATH-15` A silent TTL hop is retained as `*` and the trace continues to the destination.
- `PATH-16` Filtered PMTU is classified blackhole/icmp-filtered, not unreachable.
- `PATH-17` Clean/noisy profile defaults and per-target overrides apply; 2–5% random loss does not
  produce repeated auto-traces inside the cooldown.

## 10. Incident Lifecycle (planned)

- `INC-01` Repeated evaluations for one dedup key update one incident, not duplicates.
- `INC-02` Resolved key can be reused by a new occurrence.
- `INC-03` Two rules on one target share a group view while retaining separate evidence.
- `INC-04` Upstream firing suppresses child notifications and links the parent.
- `INC-05` Acknowledge pauses escalation; critical unacknowledged advances 0→1→2 at 10/25 min.
- `INC-06` Clear criteria resolve with recovery metrics; flapping escalates without churn.
- `INC-07` Critical payload contains target, vantage, trigger values, links and actions.
- `INC-08` Outbox rows are deduplicated and transport failure cannot change incident state.

## 11. Network Lookup Tools (planned)

Acceptance cases from `LOOKUP-TOOLS.md`; none is run yet because the tools are not implemented.

- `LOOK-01` MAC Lookup resolves 24-, 28- and 36-bit IEEE prefixes by longest match; a locally administered
  address is labelled, an unknown one returns `not found` without error.
- `LOOK-02` MX Lookup returns priority, exchange and TTL from a mocked DNS reply; a truncated UDP reply is
  retried over TCP; a mismatched ID/question is discarded.
- `LOOK-03` MX results honour TTL caching; a resolver failure reports `error` and `lookup_ms` without
  hanging, like the nslookup tool.
- `LOOK-04` SNTP calculation matches the RFC offset/delay formula against a fixed packet; the test asserts
  no clock-setting API is called, and a silent server times out within 3 s.
- `LOOK-05` Port Scanner classifies open (connect), closed (RST) and filtered (timeout) with bounded
  concurrency; a scan finishes inside the deadline.
- `LOOK-06` A public target is refused with `422` while `PINGMONITOR_PORT_SCAN_REMOTE=0`; no packet is
  sent, and enabling the flag is audited.
- `LOOK-07` RDAP lookup uses IANA bootstrap, falls back to the bundled snapshot when IANA is down, and to
  a bounded port-43 query when RDAP is unavailable.
- `LOOK-08` An oversized or redirect-looping RDAP response is discarded as a source error; a partial IP
  Lookup result still returns geolocation and ASN sections.
- `LOOK-09` A private/loopback address is classified locally and never sent to an external provider.
- `LOOK-10` Geolocation attribution is shown; absent database yields a reason, not an exception.
- `LOOK-11` Domain Whois parses registrar, dates, nameservers, status and abuse from a mocked RDAP reply;
  redacted registrant fields are labelled redacted.
- `LOOK-12` BGP Prefix/Peer v4/v6 use RouteViews JSON with `af=4|6`; a 429 causes at most one bounded retry.
- `LOOK-13` BGP ASN Information and Whois come from RDAP; Graph v4/v6 produce validated HE.net links and
  no scraped HTML is returned by the API.
- `LOOK-14` Every disabled flag path returns an explicit `422` with a readable reason.
- `LOOK-15` Invalid or oversized input (URL, shell metacharacters, 254-char domain, bad MAC, ASN out of
  range, >100 ports) is refused before any network call.
- `LOOK-16` A fifth concurrent lookup gets `429` with `Retry-After`; throttling does not affect ping runs.
- `LOOK-17` Every run writes an audit record with tool, target, outcome and client key, and no secret.
- `LOOK-18` With all external flags off and no internet, installation, monitoring and offline-capable
  lookups still work, and the UI explains which tools are disabled. (Manual, clean VM.)
