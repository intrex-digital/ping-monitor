# Tool Diagnostic Report and Architecture Resolution

**Date:** 13 December 2026
**Scope:** Ping, Traceroute, Pathping, NSLookup and Path diagnostics (MTR/PMTUD/TCP).
**Reviewers:** Network Engineer / System Engineer; resolution reviewed by Software System Architect.

## Network and system findings

### N-01 (high): `IP_TTL_EXPIRED_TRANSIT` is a normal hop response, not a tool failure

Evidence: Traceroute and Pathping to 8.8.8.8 show `IP_TTL_EXPIRED_TRANSIT` on every intermediate
hop and `IP_SUCCESS` at the destination, with 0% loss. This is expected: each router returns an ICMP
Time Exceeded message when the probe's TTL expires. The destination answers the final echo.

Problem: the UI prints the raw Windows constant, so a normal intermediate response looks like an
error. The words `IP_TTL_EXPIRED_TRANSIT` are status data, not an error verdict.

Resolution: translate statuses to readable labels and classify TTL expiry as an informational hop
response (`TTL expired (router)`), never as a failed tool. Raw status stays in the API for support.

### N-02 (high): intermediate RTT was missing before 1.7.5

Evidence: 1.7.4 screenshots showed `-` and `no RTT` on every intermediate hop while the destination
had 26 ms. Root cause: the ICMP reply converter attached `round_trip_time` only to `PingOutcome.REPLY`;
TTL expiry is an `ERROR` outcome.

Resolution: 1.7.5 preserves RTT on responder errors and uses a measured wall-clock RTT when Windows
reports zero. If the installed build predates 1.7.5, the old output is expected. Upgrade required.

### N-03 (medium): simple tools do not use the same result model as MTR

Evidence: Ping, Traceroute, Pathping and NSLookup render free-form `<pre>` lines while Path
diagnostics has a hop table. Operators must parse constants and variable whitespace.

Resolution: every tool gets a typed result table. Ping: per-packet columns. Traceroute: hop/responder/
RTT/status. Pathping: hop/sent-received/loss/min-avg-max/status/note. NSLookup: address rows plus
lookup summary. Path diagnostics keeps the MTR table and gains PMTUD/TCP tables.

### N-04 (medium): tool summaries can be read as a success verdict without the table

Evidence: a run can show `Finished` while the destination is unreachable or a middle hop is filtered.
`Finished` means the run ended, not that the network is healthy.

Resolution: summaries state destination reached/not reached and loss; the table is the primary
evidence. Include an explicit note that stars/TTL expiry are filtered/control-plane responses.

### N-05 (low): mixed status vocabulary

Evidence: same state shown as `IP_SUCCESS`, `Up`, `Destination reached`, and a green badge.

Resolution: one operator-facing vocabulary: `Reply`, `TTL expired (router)`, `No reply`, `Host
unreachable`, `Network unreachable`, `Access denied`, `Request timed out`. Raw constants only in the
API/support payload.

## Architecture decisions

1. Keep raw `status`/`status_text` in the event contract; add presentation-only labels in the SPA.
2. Introduce one reusable status-label function; do not edit tool-specific strings ad hoc.
3. Use native semantic tables with stable keys and accessible captions; no custom grid library.
4. Keep the live event stream; derive rows from it. Do not run a second request for the table.
5. Preserve the search/filter input; filter rows, not raw text.
6. Treat `IP_TTL_EXPIRED_TRANSIT` as `info`, `IP_SUCCESS` as `success`, timeouts/unreachable as
   warning/danger; color never carries meaning alone.
7. Path diagnostics PMTUD and TCP job summaries also get tables, so no tool falls back to a JSON blob.

## Acceptance criteria

- No tool output shows `IP_TTL_EXPIRED_TRANSIT` as a raw error string.
- Traceroute rows show RTT for intermediate hops on 1.7.5+; TTL expiry is labelled normal.
- Ping, Traceroute, Pathping and NSLookup each render a table, not free-form output.
- MTR hop table remains; PMTUD and TCP timing render tables.
- Search/filter and all existing actions still work.
- Frontend tests/typecheck/lint/build pass.

## Final resolution (1.7.6)

Implemented in `frontend/src/features/tools/ToolResults.tsx` and `ToolsPage.tsx`:

- Shared status translator (`toolStatus.ts`) maps all Windows ICMP codes to operator labels.
  `IP_TTL_EXPIRED_TRANSIT` is `TTL expired (router)` with an informational tone.
- Ping: packet table with sequence, result, responder, RTT, status and time.
- Traceroute: hop table with responder, RTT, status and a normal-hop explanation.
- Pathping: MTR-style per-hop statistics table (sent/received, loss, min/avg/max, jitter, status).
- NSLookup: one row per returned address plus query, resolver, lookup time and error.
- MTR: existing hop table plus translated status column.
- PMTUD: probe-size table with path MTU/classification summary.
- TCP timing: port/outcome/SYN-to-SYN-ACK/error table.
- Run failures appear as an alert below the table; finished summaries remain.

Verification: 19 test files / 66 tests pass, including new table/status tests; typecheck, lint and
production build pass. Packaged as 1.7.6.

