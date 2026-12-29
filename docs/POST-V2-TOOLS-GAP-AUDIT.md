# Post-v2 Network Tools and Workflow Gap Audit

**Date:** 2026-12-29
**Baseline:** PulseMonitor 2.0.9 (`44cc0b9`)
**Audience:** Software System Architect and QA/Test Automation
**Scope:** The 15 Tools navigation entries, 14 `/api/tools/*` endpoints, MTR/PMTUD/TCP path diagnostics, and the 2.0.9 host/target/IPAM-to-tools workflows. This is not a full implementation audit of every v2 platform area (for example LDAP, remote probes, or backup operations).

## Summary

The backend has broad unit coverage for the network lookup runners. The recovery implementation now retains bounded tool-run snapshots and surfaces expired history; path-diagnostic query failures have visible retry states. Representative frontend and browser workflows are covered, but not every tool form or context link. Local PostgreSQL-backed verification remains unavailable, while the repository's CI workflow already provisions PostgreSQL and runs those integration tests.

## Findings

### F-01 — Tool runs can become permanently stuck after a WebSocket gap or buffer eviction

**Priority:** P2 — functional/reliability
**Status:** Addressed with bounded process-local recovery

- The browser retains only the latest 500 tool events in [liveStore.ts](../frontend/src/features/live/liveStore.ts#L10) and trims older events in [liveStore.ts](../frontend/src/features/live/liveStore.ts#L59).
- The live endpoint subscribes to messages after the connection is accepted and forwards new messages; it has no replay or run-status recovery path in [live.py](../backend/app/api/live.py#L61).
- The Tools page previously kept recent run IDs only in component state. It now stores a tab-scoped list in `sessionStorage` and recovers run snapshots from the authenticated `/api/tools/runs/{run_id}` endpoint.

**Resolution:** The service retains at most 250 runs, 256 events per run, and one hour of inactivity. Live events continue to stream as before; clients can fetch a snapshot after a socket gap or page remount. Once history expires or the server restarts, the page presents an explicit unavailable state instead of showing an indefinite spinner.

**Limitation:** This is intentionally process-local, not durable across server restarts and not shared across multiple application workers. A durable, cross-worker history would require shared storage and is outside this fix.

**Verification:** Backend tests cover bounded history, snapshot retrieval, expiry, and recovered terminal events. Frontend tests cover a deep-linked run restored after remount and an expired run's unavailable state.

### F-02 — Path-diagnostic polling and trace-read errors are not surfaced

**Priority:** P2 — functional/diagnostics UX
**Status:** Addressed

The page now renders accessible error alerts for failed diagnostic-job and trace reads, with explicit retry controls. Start-request errors remain visible as before.

**Verification:** A component regression test simulates a failed status request, checks the visible message, retries, and confirms the recovered job status.

### F-03 — UI-to-API and v2.0.9 context workflows lack regression coverage

**Priority:** P2 — test coverage gap
**Status:** Partially addressed; representative workflows now covered

- The page now has interaction coverage for a deep-linked port scan, session result recovery, expired history, and diagnostic-status retry.
- The Playwright suite includes an authenticated local port-scan flow asserting query-prefilled values and a terminal open-port result.

**Remaining gap:** These are representative flows, not exhaustive interaction coverage for every tool form or every v2.0.9 context link. Continue adding focused tests as those workflows are changed.

### F-04 — Persisted path-diagnostic tests did not run in this environment

**Priority:** P3 — local verification limitation
**Status:** CI coverage already exists; local database-backed tests remain environment-dependent

All four tests in [test_diagnostics.py](../backend/tests/test_diagnostics.py) were skipped locally because PostgreSQL was unavailable. The existing [CI workflow](../.github/workflows/ci.yml) already provisions PostgreSQL 17, sets `PINGMONITOR_TEST_DATABASE_URL`, and runs the backend suite, including these integration tests.

**Action:** No CI wiring change was needed. Confirm the existing integration job remains required by repository branch protection and green for changes to diagnostic persistence, migrations, or polling; branch-protection settings are managed outside this repository.

## Coverage reviewed

| Tool group | Existing backend coverage reviewed |
|---|---|
| Ping, traceroute, pathping, NSLookup | `test_tools.py` |
| MTR, PMTUD, TCP timing | `test_path_engine.py`, `test_diagnostics.py` (database tests skipped here) |
| DNS, MX, SNTP, MAC | `test_dns_rr.py`, `test_mx_lookup.py`, `test_sntp_lookup.py`, `test_mac_lookup.py` |
| Port scan | `test_port_scan.py` |
| IP lookup, Domain Whois, BGP | `test_lookup_runners.py`, `test_bgp.py`, `test_ipinfo.py`, `test_rdap.py` |
| Public IP, IP blacklist | `test_ip_tools.py` |

This is evidence of runner-level coverage, not a claim that every external provider or live network path was exercised.

## Verification run

- Frontend: 26 test files, 100 tests passed; ESLint, TypeScript typecheck, and production build passed.
- Backend: full `pytest -q` passed; targeted `test_tools.py` passed (26 tests); Ruff passed for the changed backend files.
- Playwright: all 3 browser tests were discovered. Local execution of the authenticated port-scan flow was skipped because `ADMIN_PASSWORD` is not configured; CI supplies it and runs the browser smoke against the local app.
- PostgreSQL-dependent diagnostic tests were skipped locally because PostgreSQL was unavailable. The existing CI integration job provisions PostgreSQL 17 and runs the backend suite.
