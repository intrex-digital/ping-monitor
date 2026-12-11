# Test Plan

This defines what **working** means for PingMonitor. Tick a box only after seeing the expected result.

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
