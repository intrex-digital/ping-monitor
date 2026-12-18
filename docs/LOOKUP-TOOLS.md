# Network Lookup Tools — Technical Design

**Status:** Proposed — documentation gate only. No code, schema or installer changes are made by this
document. New ADR-039…047 record the decisions; they await the owner's approval before implementation.

**Scope:** add seven on-demand lookup tools to the existing Tools surface: IP Lookup (Whois +
geolocation), Port Scanner, MAC Lookup, MX Lookup, SNTP Lookup, Domain Whois and BGP Information
(ASN Information, Graph v4/v6, Prefix v4/v6, Peer v4/v6, Whois). This document is the research,
requirements, design, failure analysis and task plan those tools will be built from.

## 1. Why this is a documentation gate

`RULES.md` requires the PRD, architecture/design document, relevant ADRs and test plan to be updated
before code or schema changes for a major feature. It also says a recorded decision cannot change
silently. The PRD currently names **"BGP looking-glass integration" as a non-goal** (Path Diagnostics
Direction). BGP Information directly reverses that, so ADR-046 marks the old non-goal superseded and
`PRD.md` is edited in the same change. The owner should confirm that reversal before TASK-089 starts.

A second conflict is structural: the product is designed to install and run with **no internet**
(`TEST_PLAN.md` INS-02), and `SECURITY.md` says anyone who can reach the HTTP port sees only the
public status page. Three of the seven tools need third-party internet (IP Lookup and Domain Whois for
registration data, BGP Information for its structured feeds); MX and SNTP can use an operator-owned
resolver/server. The design therefore makes all external egress opt-in and best-effort, so an air-gapped
install remains fully valid.

## 2. What the research found

These are the source facts the design is built on. URLs are recorded as provenance, not as runtime
dependencies; the build will pin and verify any data it bundles.

### 2.1 Registration data (IP Whois, Domain Whois, BGP Whois)

- WHOIS (RFC 3912, port 43) is plain text with no standard discovery or response schema.
- RDAP (RFC 7483/7484/9083) is the structured JSON-over-HTTPS successor. IANA publishes machine-readable
  bootstrap files at `https://data.iana.org/rdap/{dns,ipv4,ipv6,asn}.json`. The DNS file fetched during
  this research is current (`publication` 2026-12-02) and maps TLDs — including many IDN `xn--` forms —
  to RDAP service URLs. Some entries are still plain `http://`, so the client must not assume TLS
  everywhere.
- IANA still lists port-43 WHOIS servers for most ccTLDs, so RDAP alone cannot be the only path. A
  bounded port-43 fallback is needed for TLDs/registries without RDAP.
- The project already has a port-43 client pattern in `network/path_enrich.py` (Team Cymru ASN), with a
  two-second timeout and graceful null on failure. Reuse that shape, not a new mechanism.
- Registrant details are frequently redacted; the UI must show `redacted`/`not disclosed` rather than
  pretending a field is missing because of a parser bug.

### 2.2 Geolocation

- MaxMind GeoLite2 (City/Country/ASN) is free but requires a MaxMind account, a licence key at download
  time, acceptance of the GeoLite2 EULA, and prominent attribution (CC BY-SA 4.0). The EULA requires old
  copies to be replaced, so a bundled copy needs an update path, not a one-time file.
- DB-IP City Lite is also CC BY-SA 4.0 with attribution and can be downloaded without a key; it is a
  viable offline alternative if the MaxMind account requirement is unwanted.
- Online geolocation APIs (ipinfo, ip-api, ipbase and similar) are simple but add egress, rate limits,
  API keys and a data-sharing question. They are an optional fallback, never the default.
- Private, loopback, link-local and reserved addresses must be classified locally; they must not be sent
  to a geolocation provider.

### 2.3 MAC / OUI

- IEEE publishes the registries at `https://standards-oui.ieee.org/oui/oui.txt` and `/oui/oui.csv`, plus
  the MA-M and MA-S registries. `oui.txt` maps the first three bytes (24-bit MA-L) and also lists 28- and
  36-bit assignments; a combined public mirror is about 1.8 MB of text.
- Correct lookup needs **longest-prefix match** across MA-L (24 bit), MA-M (28 bit) and MA-S (36 bit),
  not only the first three bytes.
- Locally administered addresses (the second nibble is 2, 6, A or E) have no registered vendor and must
  be labelled as such.
- IEEE data is public; the build still records the source URL, retrieval date and a SHA-256 so the bundle
  is reproducible and reviewable.

### 2.4 MX records

- The existing `nslookup` tool resolves A records through the system resolver (`socket.getaddrinfo`),
  which cannot request arbitrary record types. MX therefore needs a small DNS client that builds a DNS
  query (QTYPE 15) itself.
- Query the system/configured resolver over UDP, fall back to TCP on truncation, validate the response
  ID and question, cap the answer count and packet size, and cache by the record TTL. No `nslookup.exe`
  or other shell command — `SECURITY.md` forbids it — and no new dependency before approval.

### 2.5 SNTP

- SNTPv4 (RFC 4330, refined by RFC 5905) is a one-shot UDP client on port 123 using the 48-byte NTP
  packet. Offset is `((t1 - t0) + (t2 - t3)) / 2` and round-trip delay is `(t3 - t0) - (t2 - t1)`.
- The tool is **read-only**: it sends one request and reports offset/delay/jitter/stratum/reference.
  It must never call `SetSystemTime` or adjust the Windows clock.
- Servers should be operator-configured (an internal DC or local NTP is ideal), not a hard-coded public
  pool; an air-gapped site then works without egress. One packet per request, 2–3 s timeout.

### 2.6 Port scanning (safety-critical)

- TCP **connect** is unprivileged and reuses the existing `network/tcp.py` `TcpProbe`. SYN scanning needs
  raw sockets, which the PRD/path design explicitly exclude. RST means closed; timeout means filtered;
  an open port completes the handshake.
- Scans are active traffic to another host. They must be bounded (port list, count, timeout, concurrency,
  deadline) and **audit-logged**, and are authorised use only — the operator is expected to scan their own
  hosts. By default the target must be loopback, RFC1918 or link-local; reaching a public address needs an
  explicit opt-in flag.
- No shell command, no banner grabbing, no service-version probes, no UDP sweep in stage 1.

### 2.7 BGP Information (bgp.he.net)

- `https://bgp.he.net/AS{asn}` exposes exactly the requested views as tabs/anchors: AS Info, Graph v4,
  Graph v6, Prefixes v4, Prefixes v6, Bogon, Peers v4, Peers v6, Whois, RDAP, IRR, IX and Traceroute.
  Common anchors are `#_graph4`, `#_graph6`, `#_prefixes`, `#_prefixes6`, `#_peers` and `#_peers6`.
- **There is no official HE.net API.** Large parts of the page (prefix counts, propagation graphs) are
  rendered client-side: a plain HTTP fetch returns `Loading...` placeholders. Server-side HTML scraping
  would be incomplete, brittle to layout changes, and has unclear terms of use. It also conflicts with
  `SECURITY.md`'s "render untrusted text as text" rule because scraped HTML must be parsed and sanitised.
- A supported alternative exists: the **RouteViews API** (`https://api.routeviews.org/docs`), JSON with
  guest access at 1 request/second (10/s with a PeeringDB-authenticated key). Useful endpoints:
  `/asn/{asn}?af=4|6` (originated prefixes), `/prefix/{prefix}` (origin, AS path, RPKI),
  `/rib/peers?asn={asn}&af=4|6` and `/rib/adjacent-asn/{asn}?af=4|6` (peers), and `/rpki?asn=` /
  `/rpki?prefix=`. It does **not** provide the ASN name/country, the propagation graphs or WHOIS.
- Therefore the design splits the eight views: RouteViews supplies Prefix v4/v6 and Peer v4/v6; RDAP
  supplies ASN Information and Whois; Graph v4/v6 are **validated link-outs** to HE.net rather than
  scraped images. This keeps the product's structured-data contract, avoids importing untrusted HTML,
  and degrades cleanly offline. If the owner requires in-app graphs, that is a separate ADR and a
  scraping adapter with its own maintenance cost — it is not assumed here.

### 2.8 Existing seams to reuse

- `services/tools.py` already defines the bounded run model: `validate_target`, a four-run concurrency
  cap, `ToolBusyError` → `429`, `asyncio.to_thread` for blocking calls, streaming events over the live
  hub and a `finished` event. All seven tools should use that model, not a second asynchronous framework.
- `api/tools.py` already requires a session on the whole router and audits every run with
  `client_key(request)`. New routes belong on the same router.
- `features/tools/ToolsPage.tsx` + `ToolResults.tsx` already render streamed rows as searchable tables.
  New result shapes extend that table; no new page is required.
- `core/config.py` is the only place environment flags are read. `network/path_enrich.py` already shows
  the opt-in external lookup precedent (`PINGMONITOR_ASN_LOOKUP=0`).

## 3. Requirements and quality attributes

### Functional

1. Each tool accepts a validated input and returns structured sections with a per-source status, not a
   single opaque blob. A partial answer is a successful result with a marked gap.
2. IP Lookup combines registration data, geolocation and ASN/org into one result and names its sources.
3. Port Scanner reports open/closed/filtered with the port list, timeout and duration.
4. MAC Lookup reports the longest-match vendor or `locally administered`/`not found`.
5. MX Lookup reports priority, exchange and TTL per record, plus resolver and duration.
6. SNTP Lookup reports server time, offset, delay and stratum; it never changes the system clock.
7. Domain Whois reports registrar, dates, nameservers, status and abuse contact.
8. BGP Information presents the eight requested views, with graphs as validated external links.
9. Every run is audited and every external source has an explicit on/off state visible in the UI.

### Quality-attribute scenarios

| ID | Scenario | Measure |
|---|---|---|
| Q1 | A lookup whose third party is down | Result returns within 8 s with per-source error; monitoring and other tools unaffected |
| Q2 | Machine has no internet | Offline-capable tools work; external tools show a disabled/offline state, no hang |
| Q3 | Five lookup requests arrive at once | Four run; the fifth gets `429` with `Retry-After`, as today |
| Q4 | A malicious input (URL, shell metacharacters, 10 kB domain, SSRF-style address) | `422` before any network call; nothing launched or fetched |
| Q5 | A scan of a public address with the opt-in unset | `422`; no packets sent |
| Q6 | 500 monitored hosts continue while ten lookups run | Ping interval and writer unaffected; lookups run in bounded threads only |
| Q7 | Mac vendor data missing for an address | `not found`, not an exception; longest-prefix rule verified by unit test |
| Q8 | RDAP response larger than the cap or with a mismatched question | Discarded, recorded as a source error, partial result returned |

### Non-goals for this phase

Packet capture, raw-socket SYN scanning, UDP service scanning, in-app scraping/rendering of HE.net HTML,
automatic scanning of monitored hosts, alerting from lookup results, new database tables, and changing the
system clock. IPv4 targets remain the baseline; an IPv6 address is parsed and classified locally but is
not sent to an IPv4-only source without a matching data source.

## 4. Architecture

### 4.1 Boundaries

```
Browser (Tools page)
   |  POST /api/tools/<name>  -> 202 {run_id}
   v
api/tools.py (session + audit)  ->  services/tools.py (bounded runs)
                                      |
                   +------------------+-------------------+
                   |                  |                   |
          network/lookup/*.py   network/tcp.py     bundled data
          (RDAP, WHOIS 43,     (TCP connect)      (OUI, GeoIP)
           DNS RR, SNTP)
                   |
          IANA bootstrap / RIR / RouteViews / operator DNS or NTP
```

- **No schema or migration.** Like existing tools, results are streamed and held in the browser's 500-event
  buffer. Only small, derived caches are kept (in memory with TTL, plus build-time data files under
  `ProgramData` where an update path exists).
- **All network code stays in `network/`.** Only `repositories/` touches PostgreSQL; nothing new touches it.
- **The monitor engine is untouched.** Lookup runs share the four-run cap, never the engine's ping pool.

### 4.2 New modules

| Module | Responsibility |
|---|---|
| `network/lookup/validation.py` | IPv4/domain/MAC/ASN validators; local-address classification; length and character limits |
| `network/lookup/client.py` | Bounded HTTP/HTTPS, port-43 and UDP clients: timeouts, response caps, `to_thread` wrappers, per-source errors |
| `network/lookup/rdap.py` | IANA bootstrap discovery (cached + bundled snapshot), RDAP query and field extraction; port-43 fallback |
| `network/lookup/geolocation.py` | Bundled City/ASN database reader; local/private classification; attribution string |
| `network/lookup/oui.py` | IEEE OUI longest-prefix lookup over the bundled registry; locally-administered handling |
| `network/lookup/dns_rr.py` | Minimal DNS MX query (UDP with TCP fallback, ID/question validation, TTL cache) |
| `network/lookup/sntp.py` | One-shot NTP client: packet build, offset/delay, stratum, no clock change |
| `network/lookup/bgp.py` | RouteViews adapters (prefixes, peers) + RDAP-backed ASN info/Whois + validated HE link builder |
| `services/lookup_tools.py` | The seven tool runners, result dataclasses and the concurrency/rate-limit gate |
| `api/lookup_tools.py` or additions to `api/tools.py` | Session-protected routes and audit (one router preferred) |

### 4.3 API contract (same pattern as existing tools)

All routes require a session, return `202 {run_id}`, stream `started` / `result` / `finished` (or `failed`)
events over `WS /api/live` with `type: "tool"`, and audit `tool.<name>` with the client key. A `finished`
event carries the complete structured result so a client that missed intermediate events still has it.

| Route | Input | Result sections |
|---|---|---|
| `POST /api/tools/ip-lookup` | `address` (IPv4 or hostname) | classification, registration, geolocation, ASN, sources, errors |
| `POST /api/tools/port-scan` | `address`, `ports` (preset name or bounded list) | open, closed, filtered, target, duration |
| `POST /api/tools/mac-lookup` | `address` (MAC) | input, normalised OUI, vendor, match length, source |
| `POST /api/tools/mx-lookup` | `domain` | records (priority/exchange/TTL), resolver, duration |
| `POST /api/tools/sntp-lookup` | `server`, optional `port` | server time, offset, delay, stratum, reference |
| `POST /api/tools/domain-whois` | `domain` | registrar, dates, nameservers, status, abuse, source |
| `POST /api/tools/bgp-info` | `asn`, `view` (`info\|graph4\|graph6\|prefix4\|prefix6\|peer4\|peer6\|whois`) | view-specific rows or a validated link |

Error semantics mirror `api/tools.py`: `422` for invalid/forbidden input, `429` with `Retry-After` when the
run cap or a per-tool rate limit is hit, `failed` event for a downstream error. No tool returns external
HTML to the browser.

### 4.4 Configuration and egress policy

New flags in `core/config.py`, all defaulting to **off** for outbound traffic:

| Flag | Default | Purpose |
|---|---|---|
| `PINGMONITOR_EXTERNAL_LOOKUPS` | `0` | Master switch for any request that leaves the machine |
| `PINGMONITOR_RDAP_LOOKUPS` | `0` | RDAP/WHOIS and IANA bootstrap refresh |
| `PINGMONITOR_GEOIP_DB` | bundled path | Offline GeoIP database location; empty disables geolocation |
| `PINGMONITOR_OUI_DB` | bundled path | OUI registry location; empty disables MAC vendor lookup |
| `PINGMONITOR_DNS_RESOLVER` | system | Resolver used for MX; empty means system resolver |
| `PINGMONITOR_SNTP_SERVER` | empty | Explicit NTP server; empty disables SNTP Lookup |
| `PINGMONITOR_BGP_SOURCE` | `routeviews` | `routeviews` (structured) or `off`; never `scrape` by default |
| `PINGMONITOR_PORT_SCAN_REMOTE` | `0` | Permit scanning non-local addresses |
| `PINGMONITOR_LOOKUP_CACHE_TTL` | `3600` | Max TTL for cached external responses (bootstrap: 7 days) |

The shared limiter allows 10 calls per 60 seconds per (tool, client) — `DEFAULT_RATE_LIMIT` in
`services/lookups.py` — and a fifth *concurrent* run still gets `429` from the existing tool service.
`LookupRuntime` bundles the policy, limiter and in-memory cache for the application to attach when the
routes are built in TASK-083…090. TASK-082 implements this infrastructure only: no route, tool runner
or application wiring changes yet.

Firewall impact: the installer opens **only the inbound web port** today. It must not add outbound rules
implicitly; an operator who enables external lookups allows outbound DNS/53, HTTPS/443 and UDP/123 as
needed. The UI shows which tools are enabled and why a disabled tool cannot run.

### 4.5 Caching and data ownership

- IANA bootstrap: bundled build-time snapshot plus an in-memory copy refreshed at most daily; a failed
  refresh leaves the snapshot usable.
- RDAP/WHOIS: in-memory per-query cache, TTL capped by `PINGMONITOR_LOOKUP_CACHE_TTL` and the record's
  own `expires`/TTL where present; no disk persistence of registrant data.
- MX: honour the DNS TTL, capped at the same maximum.
- OUI/GeoIP: read-only bundled files; a build-time script fetches, verifies SHA-256 and writes attribution.
  An operator may point the flags at an updated file; the app never downloads data at runtime.
- No lookup result is written to PostgreSQL in this phase.

## 5. Security and privacy

- **Egress is a feature, not a default.** A disabled external tool returns a clear `422` ("external
  lookups are disabled"), never a silent empty result.
- **Input validation before any I/O.** Domain: FQDN syntax, ≤253 chars, IDN accepted only as punycode, no
  scheme/path/userinfo/whitespace. IP: strict `ipaddress` parse. MAC: six octets or 12 hex digits. ASN:
  `AS` prefix optional, integer 1…4294967295. Ports: preset or explicit list, ≤100 entries, 1…65535.
- **SSRF containment:** a hostname is resolved once, then validated; private/loopback/reserved results are
  classified locally and are never sent to an external WHOIS/geolocation/BGP service. Redirects in RDAP
  clients are capped and re-validated; unlimited redirect following is forbidden.
- **No shell, no HTML injection.** No `nslookup.exe`, `ping.exe`, `w32tm` or other process. External text
  is rendered as table cells only; `dangerouslySetInnerHTML` remains forbidden.
- **Resource bounds:** 5 s per external request, 8 s composite budget, 64 KiB response cap, 20 MX records,
  100 ports, 4 concurrent runs, per-tool rate limit, all result rows truncated to schema limits.
- **Audit:** every run records tool, target, source addresses where relevant, outcome and client key —
  never a password, token or full URL with credentials.
- **Privacy notice:** IP/Domain/Whois/BGP lookups disclose the queried value and the monitor's source IP
  to third parties. `SECURITY.md` and the Tools UI say so; `PINGMONITOR_EXTERNAL_LOOKUPS=0` is the default.
- **Authorised scanning:** the Port Scanner is for hosts the operator is responsible for. It is TCP-connect
  only, local-network by default, rate limited and audited; public targets require an explicit flag.
- **Attribution:** the GeoIP and OUI attribution strings are shown in the Tools UI and recorded in
  `docs/RELEASE-NOTES` and the installer's third-party notices.

## 6. Failure modes and behaviour

| Failure | Behaviour |
|---|---|
| RDAP 404 / no bootstrap entry | Try port-43 fallback if enabled; else partial result with `registration: unavailable` |
| IANA bootstrap unreachable | Use bundled snapshot; mark `bootstrap: cached, <date>` |
| GeoIP database absent | Geolocation section absent with reason; registration still returned |
| DNS resolver down / truncated reply | MX `result` event with `error` and `lookup_ms`, mirroring nslookup; TCP retry attempted |
| NTP server silent | `failed`/`timeout` result after 3 s; system clock untouched |
| Port scan target unreachable | Ports reported `filtered` after timeout; scan finishes within its deadline |
| HE.net unreachable or disabled | Graph views show the validated link with a note that it opens externally and needs internet |
| RouteViews rate-limited (429) | One bounded retry after the indicated delay, then partial result; never a retry storm |
| Fifth concurrent run | `429` with `Retry-After: 5` |
| Malicious or oversized input | `422` before network I/O; audit records the refusal |

## 7. Installer and dependency impact

- Two build-time data fetches (IEEE OUI, GeoIP Lite) with pinned URL + SHA-256 and licence/attribution
  files. They increase the installer by roughly the size of the GeoIP database (tens of MB) and are
  verified at build time, not downloaded by the installed product.
- Optional Python `maxminddb` / `geoip2` reader would need owner approval per `RULES.md` before TASK-087.
  A plain binary-search file for OUI needs no dependency; a minimal MMDB reader is not proposed.
- `RULES.md` also forbids loading fonts/scripts/images from the internet — the graph links are explicit
  user actions, not automatic asset loads, and no external script is embedded.
- CI gains unit tests for every parser/validator, integration-style tests with a fake network client, and
  a mocked end-to-end run for each route. Live tests against real registries/NTP are manual and opt-in.

## 8. Test plan summary

See `TEST_PLAN.md` section 11 for the `LOOK-01…LOOK-18` acceptance cases. Highlights: longest-prefix OUI
match and locally-administered MAC; MX response validation and TTL cache; NTP offset formula and no clock
change; port classes, local-only guard and 429; RDAP bootstrap fallback and response cap; partial results
on each source failure; every disabled flag path; audit records; and unchanged ping/tools behaviour when
all flags are off.

## 9. Task plan

Added to `TASKS.md` as Phase 15, in dependency order:

| Task | Deliverable |
|---|---|
| TASK-081 | This documentation gate: research, PRD, ARCHITECTURE, DESIGN, ADR-039…047, SECURITY, TEST_PLAN, TASKS, MEMORY |
| TASK-082 | Lookup infrastructure: flags, validators, bounded clients, cache, shared result types, rate limit, audit |
| TASK-083 | MAC Lookup: bundled OUI data, longest-prefix reader, route, UI panel |
| TASK-084 | MX Lookup: DNS RR client, TTL cache, route, UI panel |
| TASK-085 | SNTP Lookup: one-shot NTP client, route, UI panel |
| TASK-086 | Port Scanner: TCP-connect runner, local-only guard, bounds, route, UI panel |
| TASK-087 | IP Lookup: RDAP + bundled geolocation, sources/attribution, route, UI panel |
| TASK-088 | Domain Whois: RDAP dns bootstrap + port-43 fallback, route, UI panel |
| TASK-089 | BGP Information: RouteViews prefix/peer, RDAP ASN/whois, HE link views, UI tabs |
| TASK-090 | Final integration: Tools layout, result table shapes, installer data/attribution, CI tests, manual offline run, release notes |

## 10. Open questions for the owner

1. Approve reversing the PRD non-goal on BGP looking-glass integration (ADR-046), and accept link-out graphs
   instead of scraped in-app graphs?
2. Accept **external lookups disabled by default**, with the UI explaining how to enable them? This keeps
   the offline install guarantee but means a fresh install shows "disabled" for four tools.
3. Choose the offline geolocation source: MaxMind GeoLite2 (account + EULA + licence key at build time) or
   DB-IP City Lite (no key, CC BY-SA 4.0) — both need attribution and an update path.
4. Approve bundling the IEEE OUI/GeoIP files and any new Python reader dependency; confirm installer size
   is acceptable.
5. Confirm the Port Scanner's local-network default and the exact preset port list (and whether any public
   target should ever be permitted).
6. Confirm RouteViews guest rate (1 req/s) is acceptable, or supply a PeeringDB API key for 10 req/s.
