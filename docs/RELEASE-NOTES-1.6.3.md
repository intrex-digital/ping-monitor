# PulseMonitor 1.6.3

Expanded tool and workflow documentation.

## What changed

- Added a **tool reference** covering Ping, Traceroute, Pathping, NSLookup, MTR, PMTUD and TCP timing.
- Added **why each tool is needed**, what input it takes and which fields to read.
- Added a result-reading guide: reply/timeout/error, stars and filtered hops, rate-limit flags,
  jitter, path hashes, PMTUD classes and TCP refused/timeout.
- Added a **choose-the-right-tool** table and worked scenarios:
  intermittent loss, ICMP filtering, MTU blackhole, DNS failure, TCP service failure and route change.
- Added tool limits and safe-use guidance.
- Mirrored all new material in easy Bangla.

## Verification

- Frontend tests, typecheck, lint and production build pass.
- English and Bangla content remains valid and renders.
- Packaged version is `1.6.3`.
