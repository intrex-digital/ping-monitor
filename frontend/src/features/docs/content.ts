/** Bilingual documentation content, following the supplied eight-section manual template. */

export type DocLanguage = 'en' | 'bn'

export interface DocTable {
  readonly headers: readonly string[]
  readonly rows: readonly (readonly string[])[]
}

export type DocBlock =
  | { readonly kind: 'heading'; readonly text: string }
  | { readonly kind: 'paragraph'; readonly text: string }
  | { readonly kind: 'bullets'; readonly items: readonly string[] }
  | { readonly kind: 'table'; readonly table: DocTable }
  | { readonly kind: 'image'; readonly src: string; readonly alt: string; readonly caption: string }
  | { readonly kind: 'note'; readonly text: string }

export interface DocSection {
  readonly id: string
  readonly title: string
  readonly blocks: readonly DocBlock[]
}

export const DOC_VERSION = '2.0.11'

export const EN_SECTIONS: readonly DocSection[] = [
  {
    id: 'overview',
    title: '1. Document Control & Overview',
    blocks: [
      {
        kind: 'paragraph',
        text: 'PulseMonitor is a self-hosted Windows network-monitoring application. It runs continuous ICMP, TCP and UDP probes, keeps the results in a local PostgreSQL database, and presents the public status page, console, targets, alerts, logs and network tools in one web interface.',
      },
      {
        kind: 'table',
        table: {
          headers: ['Field', 'Detail'],
          rows: [
            ['Tool name', 'PulseMonitor'],
            ['Current version', DOC_VERSION],
            ['Release date', '30 December 2026'],
            ['Document status', 'Live'],
            ['Primary maintainer', 'PulseMonitor engineering team'],
          ],
        },
      },
      { kind: 'heading', text: 'Purpose' },
      {
        kind: 'paragraph',
        text: 'The product answers three operational questions: is a host reachable now, what is the quality of the path over time, and why did it fail? It combines uptime history, latency and loss evidence, incident records and on-demand diagnostics so an operator can move from a red status to a useful conclusion without leaving the application.',
      },
      { kind: 'heading', text: 'Target audience' },
      {
        kind: 'bullets',
        items: [
          'End users and service-desk staff: read the public status page, acknowledge incidents and collect basic evidence.',
          'Network and systems administrators: add targets, tune intervals, import hosts and run path diagnostics.',
          'Technical integration teams: maintain the Windows services, PostgreSQL database, backups and upgrades.',
        ],
      },
      {
        kind: 'note',
        text: 'PulseMonitor is intended for a trusted management network. The console requires a username and password; accounts with two-factor authentication enabled are prompted for an authenticator code on a separate screen. The public status page is read-only and exposes host names and current states.',
      },
    ],
  },
  {
    id: 'requirements',
    title: '2. System Requirements & Prerequisites',
    blocks: [
      { kind: 'heading', text: 'Hardware and operating system' },
      {
        kind: 'table',
        table: {
          headers: ['Item', 'Minimum', 'Recommended'],
          rows: [
            ['Operating system', 'Windows 10/11 x64', 'Windows 11 x64, current updates'],
            ['Processor', '2 cores, 2.0 GHz', '4 cores'],
            ['Memory', '4 GB', '8 GB'],
            ['Free disk', '1 GB plus database growth', '20 GB or more for long retention'],
            ['Display', '1280 x 720', '1920 x 1080'],
          ],
        },
      },
      { kind: 'heading', text: 'Software and network' },
      {
        kind: 'bullets',
        items: [
          'Microsoft Edge, Google Chrome or Mozilla Firefox, current version.',
          'Administrator rights to install or upgrade the Windows services.',
          'TCP 59698 for the web UI by default; PostgreSQL listens only on the local machine.',
          'Outbound ICMP echo and TCP/UDP probe traffic to monitored targets.',
          'ICMP Time Exceeded is needed for useful traceroute and MTR results; some routers filter it.',
        ],
      },
      { kind: 'heading', text: 'Accounts and permissions' },
      {
        kind: 'bullets',
        items: [
          'The administrator username and password created during a new installation; existing usernames are preserved on upgrade.',
          'Access to the Windows Services console or an elevated PowerShell window for service recovery.',
          'A PostgreSQL backup location on a separate volume or protected share.',
        ],
      },
    ],
  },
  {
    id: 'installation',
    title: '3. Installation & Setup Guide',
    blocks: [
      {
        kind: 'image',
        src: '/docs/screen-login.png',
        alt: 'PulseMonitor login screen',
        caption: 'The sign-in screen on a fresh installation.',
      },
      {
        kind: 'image',
        src: '/docs/screen-login-2fa.png',
        alt: 'PulseMonitor two-factor verification screen',
        caption:
          'This authenticator-code step appears only when two-factor authentication is enabled.',
      },
      { kind: 'heading', text: 'Install or upgrade' },
      {
        kind: 'bullets',
        items: [
          'Download PulseMonitor-Setup.exe from the GitHub Releases page.',
          'Compare the SHA-256 checksum published with the release before running it.',
          'Right-click the installer and choose Run as administrator. Accept the UAC prompt.',
          'Keep the default installation directory unless the machine has a documented reason to change it.',
          'The installer creates the PulseMonitor and PulseMonitorDatabase services, initialises PostgreSQL, generates a self-signed TLS certificate and starts the web UI over HTTPS.',
          'On a new installation, create the first administrator username and password. Upgrades preserve the existing username.',
          'Open https://localhost:59698/ and sign in with that username and password. If two-factor authentication is enabled, enter the code on the next screen.',
        ],
      },
      { kind: 'heading', text: 'Verify the installation' },
      {
        kind: 'bullets',
        items: [
          'Open http://localhost:59698/healthz. It should report status ready, database true and engine true.',
          'Open Services and confirm PulseMonitor and PulseMonitorDatabase are Running and set to Automatic.',
          'In PowerShell run: & "C:\\Program Files\\PulseMonitor\\PulseMonitor\\PulseMonitor.exe" --version',
          'The version must match the installer and the release notes.',
        ],
      },
      {
        kind: 'note',
        text: 'Upgrades preserve the database. Take a database backup before a major upgrade and never delete the PostgreSQL data directory to solve a login problem.',
      },
    ],
  },
  {
    id: 'ui',
    title: '4. User Interface Overview',
    blocks: [
      {
        kind: 'image',
        src: '/docs/screen-public.png',
        alt: 'Public status page',
        caption: 'Public status page: read-only current health for everyone on the network.',
      },
      {
        kind: 'table',
        table: {
          headers: ['Screen / section', 'Description', 'Key actions'],
          rows: [
            [
              'Top bar',
              'Shared navigation, theme toggle, monitoring service toggle and live connection state.',
              'Move between Public, Console, Targets, Alerts, Logs, Docs, Settings and Tools; start/stop background monitoring; sign out.',
            ],
            [
              'Public',
              'Read-only status page for the operations floor or wall display.',
              'Scan host cards; no changes are possible.',
            ],
            [
              'Console',
              'Main operator dashboard (1.x hosts engine).',
              'Add one or multiple hosts ("Add more"), edit, delete, import CSV/TSV, export, reset and inspect live loss and latency.',
            ],
            [
              'Targets',
              'Version 2 target inventory with protocol, port, interval and incident fields.',
              'Create targets manually or pick from the Console device list; inspect state, 1m/1h rollups, samples and incidents.',
            ],
            [
              'IP Address Management',
              'ISP-grade IPv4/IPv6 inventory for APNIC and upstream blocks, customers, subnet allocations, assignment history, address records, utilization and IANA reference data.',
              'Maintain source blocks and customers; assign/release prefixes with quarantine; preview split/resize/merge; stage bulk imports; search IPs; review and export reports.',
            ],
            [
              'Alerts',
              'Firing and resolved incidents.',
              'Filter, acknowledge, inspect suppression and escalation.',
            ],
            ['Logs', 'Outage status-event history.', 'Filter by host and open/closed state.'],
            [
              'Tools',
              'Grouped tool switcher with 13 on-demand network and lookup tools.',
              'Run Ping, Traceroute, Pathping, Path diagnostics, DNS, MX, NSLookup, IP, Domain Whois, BGP, MAC, SNTP and Port scan; export CSV/JSON.',
            ],
            [
              'Docs',
              'This bilingual technical and operations manual.',
              'Switch English/Bangla, jump to a section, print or save as PDF.',
            ],
            [
              'Settings',
              'Tabbed configuration for monitoring, lookup privacy/resolvers and security.',
              'Tune probe timing presets, toggle external lookups, set SNTP/MX resolvers and IPinfo token, toggle service, change password.',
            ],
          ],
        },
      },
      { kind: 'heading', text: 'Reading the status colours' },
      {
        kind: 'bullets',
        items: [
          'Up: replies are arriving and loss is within the configured threshold.',
          'Degraded/Warning: replies are arriving but loss or latency is elevated.',
          'Down: consecutive probes are failing; check the incident and run a trace.',
          'Unknown: no recent sample, the engine is stopped or the target has not been probed yet.',
        ],
      },
      { kind: 'heading', text: 'IP Address Management' },
      {
        kind: 'image',
        src: '/docs/screen-ipam-prefixes.png',
        alt: 'IPAM managed prefix inventory',
        caption:
          'Managed IPv4 and IPv6 blocks with their containment hierarchy and safe subnet allocation actions.',
      },
      {
        kind: 'paragraph',
        text: 'Open Manage → IP Address Management. Use Managed prefixes for address space acquired from APNIC or an upstream provider. The ISP manager tab joins customer records, source provenance, allocation history, bulk import, operations and reports. The separate IANA workspace is a protocol reference, not a record of your public allocations.',
      },
      {
        kind: 'bullets',
        items: [
          'Register root blocks with canonical CIDR, VRF, source/reference, dates and optional site/VLAN. Record APNIC/upstream source type, provider, contract, netname, received date and return obligation under ISP manager → Source blocks.',
          'Maintain normalized customer contacts and account codes. Assign each prefix with an effective start date, assignment type, order reference and optional monitoring-target link for the customer gateway.',
          'Release ends the assignment and starts a configurable quarantine (90 days by default). Retirement and address-record release preserve history; they do not hard-delete inventory.',
          'Allocate/split into free aligned child prefixes, resize or merge compatible ranges, and summarize routes. Preview the exact CIDRs before confirming; the backend revalidates the live state on execution.',
          'The bulk importer stages CSV, TSV, text, XLS, XLSX or ODS files. Review row errors, skip invalid rows or correct the source, then explicitly commit. Committed batches can be undone only if no subsequent records depend on them.',
          'Address rows are generated and paginated on demand; large IPv6 ranges are not materialized. Each address record can include DNS, use, device/interface/MAC, ownership, location, site, target, ticket, dates and custom string fields.',
          'Exact-IP search shows the containing prefix and assignment history. Block/customer/provider/return-obligation reports support CSV and PDF export; APNIC text export is a review-only draft.',
          'Monitoring shows expiry and capacity warnings from saved dates and utilization thresholds. It does not probe every address and does not send email notifications.',
          'IANA synchronization downloads both official family registries and commits the snapshot only after both validate. It never imports special-purpose ranges as managed ISP prefixes.',
        ],
      },
      {
        kind: 'image',
        src: '/docs/screen-ipam-assignments.png',
        alt: 'Customer prefix assignment and history',
        caption:
          'Customer assignment details, linked gateway target, effective date and historical release records.',
      },
      {
        kind: 'image',
        src: '/docs/screen-ipam-addresses.png',
        alt: 'Paginated address records',
        caption:
          'A generated address page with exact IP search and metadata editing for recorded addresses.',
      },
      {
        kind: 'image',
        src: '/docs/screen-ipam-import.png',
        alt: 'IPAM import validation preview',
        caption:
          'Staged import preview shows row-level validation before an operator commits valid records.',
      },
      {
        kind: 'image',
        src: '/docs/screen-ipam-monitoring.png',
        alt: 'IPAM capacity monitoring',
        caption:
          'Expiry and utilization alerts use configured thresholds and saved allocation metadata.',
      },
      {
        kind: 'note',
        text: 'Same-VRF sibling ranges cannot overlap; a child must be strictly contained in its parent. Free space is derived, not preallocated. All change routes require an authenticated session, and viewer accounts are read-only.',
      },
    ],
  },
  {
    id: 'workflows',
    title: '5. Step-by-Step Operational Workflows',
    blocks: [
      { kind: 'heading', text: 'Workflow 1: sign in and check the estate' },
      {
        kind: 'bullets',
        items: [
          'Open the application URL and sign in.',
          'Confirm the top-bar live indicator says Live. Offline means the WebSocket is reconnecting and values may be stale.',
          'Start on Console and scan the red or warning cards.',
          'Open Alerts to see whether the condition is already an incident; acknowledge it if you own the response.',
        ],
      },
      { kind: 'heading', text: 'Workflow 2: add or edit a monitored host' },
      {
        kind: 'image',
        src: '/docs/screen-targets.png',
        alt: 'Targets page',
        caption: 'Targets page with protocol, port, interval and alert profile fields.',
      },
      {
        kind: 'bullets',
        items: [
          'In Console, click Add host to add one device, or click Add more inside the dialog to queue multiple devices in a single submission.',
          'In Targets, click Add target and either enter fields manually or choose a host from "Pick from Console device list" to auto-fill Description, Host or IP, and Site.',
          'Choose ICMP, TCP or UDP. TCP and UDP require a port; ICMP does not.',
          'Set the interval (minimum 1000 ms) and timeout. Start with 5000 ms and 1000 ms for WAN targets.',
          'Choose an alert profile: default, clean/low jitter, or noisy WAN/wireless. Use overrides only when the default is demonstrably wrong for this link.',
          'Save and confirm the first sample appears within one interval.',
        ],
      },
      { kind: 'heading', text: 'Workflow 3: import hosts from CSV' },
      {
        kind: 'bullets',
        items: [
          'Prepare a UTF-8 CSV with the headers name,address,group,notes.',
          'Open Console and choose Import.',
          'Select the file and review the preview: valid, invalid and duplicate rows are counted separately.',
          'Confirm the import and check the host list. Correct invalid rows in the source file and import only those rows again.',
        ],
      },
      { kind: 'heading', text: 'Workflow 4: run a network tool' },
      {
        kind: 'image',
        src: '/docs/screen-tools.png',
        alt: 'Network tools page',
        caption:
          'The Tools workspace and its grouped navigation, including the two IP tools covered below.',
      },
      {
        kind: 'bullets',
        items: [
          'Open Tools and choose a category from the sidebar switcher (Connectivity, DNS & Mail, Address & Routing, Time & Security).',
          'Each tool preserves its latest results inline, offers KPI summary cards, and lets you copy JSON or export CSV.',
          'Use pivot buttons (IP, Ping, DNS, Graph ASxxxx) directly inside result tables to jump into follow-up checks.',
          'External lookups (DNS, MX, SNTP pools, IPinfo, RDAP, BGP, What is my IP, IP blacklist and remote Port Scan) are disabled by default for air-gapped safety; enable them in Settings → Lookup tools.',
        ],
      },
      { kind: 'heading', text: 'Tool reference: what each tool answers' },
      {
        kind: 'table',
        table: {
          headers: ['Tool', 'Why you use it', 'What you provide', 'What to read'],
          rows: [
            [
              'Ping',
              'Quick reachability and latency check for one address.',
              'Address or hostname; packet count (1–20).',
              'KPI summary, reply/timeout per packet, RTT bar, loss, min/avg/max, jitter and ICMP status.',
            ],
            [
              'Traceroute',
              'Find the path and the first hop that stops forwarding.',
              'Address or hostname.',
              'Hop number, responder (with IP pivot), RTT bar, ICMP status and detail.',
            ],
            [
              'Pathping',
              'Measure repeated loss and latency at every hop.',
              'Address or hostname.',
              'Sent/received, loss % bar, min/avg/max/last RTT, jitter and status.',
            ],
            [
              'Path diagnostics (MTR / PMTUD / TCP)',
              'Queued MTR path hash/ASN, DF Path MTU discovery, or TCP SYN-to-SYN-ACK timing.',
              'A saved Target (plus TCP port for TCP timing).',
              'Per-hop table with probable rate-limit badge, Path MTU classification, or SYN-to-SYN-ACK ms.',
            ],
            [
              'DNS lookup',
              'Query A, AAAA, MX, NS, TXT, CNAME, SOA, PTR, SRV, CAA or ALL records.',
              'Domain (or IP for PTR), record type pill, and resolver preset (Configured, System, 1.1.1.1, 8.8.8.8, 9.9.9.9, Custom).',
              'Record type/text filters, decoded values, TTLs, responder resolver and secondary fallback indicator.',
            ],
            [
              'MX lookup',
              'Inspect mail exchangers with automatic primary → secondary resolver fallback.',
              'Domain name.',
              'Mail exchanger priority, hostname (with DNS/Ping pivots), TTL and resolver used.',
            ],
            [
              'NSLookup',
              'Quick IPv4 hostname resolution through the OS resolver.',
              'Hostname.',
              'Returned IPv4 addresses (with IP/Ping pivots) and lookup duration.',
            ],
            [
              'IP lookup',
              'Combine local scope classification, IPinfo Lite/Free geo/ASN, RDAP/port-43 and offline GeoIP.',
              'IPv4/IPv6 address or hostname.',
              'Scope, hostname, city/region/country, coordinates, ASN, org, CIDR, abuse contact and sources.',
            ],
            [
              'What is my IP',
              'Discover the public IPv4 and IPv6 addresses used by this PulseMonitor server for outbound connections.',
              'No input; click Detect server IP.',
              'One row per address family, source and timing. Either family can succeed independently; an unavailable family is shown as a partial result.',
            ],
            [
              'IP blacklist',
              'Check a public address against SpamCop SCBL and PSBL DNS blocklists.',
              'A public IPv4 or IPv6 address, or use Check blacklist from a server-egress result.',
              'Listed, not listed, unsupported or unavailable per source; response codes and the resolver used are shown. Current sources support IPv4 only.',
            ],
            [
              'Domain Whois',
              'Look up domain registration via IANA RDAP bootstrap with port-43 fallback.',
              'Domain name.',
              'Registrar, registrant (redacted when masked), created/updated/expiry dates and name servers.',
            ],
            [
              'BGP information',
              'Inspect ASN Info, interactive IPv4/IPv6 propagation graphs, originated prefixes, peers and WHOIS.',
              'AS number (e.g. AS15169) and view button.',
              'Interactive SVG graph (hover tooltip with ASN + description, role filters, zoom), and Prefixes/Peers/Neighbours tables with Description.',
            ],
            [
              'MAC vendor',
              'Offline IEEE OUI (MA-L/MA-M/MA-S) vendor lookup; nothing leaves the machine.',
              'MAC address.',
              'Vendor name, prefix length, registry and locally-administered detection.',
            ],
            [
              'SNTP time check',
              'Read-only SNTPv4 clock check across 10 curated NTP pool organizations or your configured server.',
              'NTP pool organization (e.g. pool.ntp.org, Google, Cloudflare) or Configured server.',
              'Server, Endpoint IP, Network Time, Local Start/End Time, Round Trip Delay, Offset and Stratum (with Fastest badge).',
            ],
            [
              'Port scanner',
              'Authorised hosts only: bounded TCP connect scan (up to 100 ports).',
              'Target IP/hostname and ports or preset (common, web, mail).',
              'Open/Closed/Filtered KPIs, state filter pills, per-port state and RTT.',
            ],
          ],
        },
      },
      { kind: 'heading', text: 'What is my IP: server egress address' },
      {
        kind: 'paragraph',
        text: 'This tool reports the public address of the machine running PulseMonitor—not the browser or workstation viewing the console. It makes independent HTTPS requests to ipify’s IPv4 and IPv6 endpoints. This is useful for confirming a server’s NAT egress, validating an outbound firewall change, or checking whether IPv6 is available from the server.',
      },
      {
        kind: 'image',
        src: '/docs/screen-what-is-my-ip.png',
        alt: 'What is my IP tool showing the PulseMonitor server egress addresses',
        caption:
          'Illustrative sample data (documentation-only IP ranges); the two address families are checked independently.',
      },
      {
        kind: 'bullets',
        items: [
          'Open Tools → Address & Routing → What is my IP, then select Detect server IP.',
          'The IPv4 and IPv6 checks run independently. A working IPv4 route is retained even if IPv6 is unavailable; the result is marked partial.',
          'Use Check blacklist beside an address to pass it directly to the IP blacklist tool.',
          'Requires External lookups to be enabled in Settings → Lookup tools and outbound HTTPS access from the PulseMonitor host to api.ipify.org and api6.ipify.org.',
          'The address returned is the server’s observed internet egress after NAT, VPN, proxy or gateway policy. It is not a list of local interfaces and does not reveal the browser visitor’s IP.',
        ],
      },
      { kind: 'heading', text: 'IP blacklist: DNS blocklist check' },
      {
        kind: 'paragraph',
        text: 'The blacklist tool performs reverse DNS queries for a manually entered public IP address against SpamCop SCBL and PSBL. It is a point-in-time lookup, not a complete reputation verdict or proof that a host is blocked by a particular mail service.',
      },
      {
        kind: 'image',
        src: '/docs/screen-ip-blacklist.png',
        alt: 'IP blacklist tool showing per-provider DNSBL outcomes',
        caption:
          'Illustrative sample data only—the provider statuses are mocked, not a live listing. Each provider is shown separately so listing, clean response, unsupported family and failure are not conflated.',
      },
      {
        kind: 'bullets',
        items: [
          'Open Tools → Time & Security → IP blacklist. Enter a public IPv4 or IPv6 address, or use the Check blacklist pivot from What is my IP.',
          'Private, loopback, link-local, multicast and other non-public addresses are rejected before any DNSBL query is sent.',
          'Listed means that provider returned one or more DNSBL answer records. Not listed means that the queried zone returned no listing (including NXDOMAIN).',
          'Unavailable means the DNS query failed or the resolver/provider could not give a trustworthy answer. Unsupported means the provider does not support the address family; both currently configured DNSBLs are IPv4-only.',
          'The check sends the reversed IP query name to the configured DNS resolver and the DNSBL zone. Configure resolvers in Settings; provider and resolver operators may observe the query.',
          'Enable External lookups in Settings → Lookup tools. The app queries only the two named sources, applies its normal per-client lookup limit, and provides a provider documentation link for each result.',
          'A clean result is not a guarantee that an address is reputable: lists update at different rates, use different criteria and may have false positives. Verify any listing directly with the provider before remediation.',
        ],
      },
      { kind: 'heading', text: 'Why the tools are needed' },
      {
        kind: 'bullets',
        items: [
          'A ping tells you whether the address answers; it does not tell you which hop or service is failing.',
          'A traceroute separates the local network, ISP, transit and destination. A single failing hop can be a control-plane filter rather than a forwarding outage.',
          'Pathping and MTR repeat probes, so one lost packet does not become a false conclusion. The rate-limit flag separates a router that deprioritises its own replies from a link that is really dropping traffic.',
          'NSLookup proves whether a name failure is DNS or reachability. TCP timing proves whether a service port works when ICMP is blocked.',
          'PMTUD finds the packet-size ceiling that explains "small pings work, large transfers fail" without guessing.',
          'The tools give the incident record concrete evidence: target, worker, timestamp, status, path hash and result summary.',
        ],
      },
      { kind: 'heading', text: 'How to read the results' },
      {
        kind: 'bullets',
        items: [
          'Start with the summary, then inspect individual rows. "Finished" only means the run ended; it is not a success verdict.',
          'Reply = the address answered. Timeout = nothing arrived before the deadline. Error = a local or ICMP error; read the status text and error field.',
          'In Traceroute/Pathping, a star at one hop followed by a responding destination is usually ICMP filtering or rate limiting at that hop, not proof that the hop dropped user traffic.',
          'Loss at hop k with zero loss at hop k+1 is flagged as a probable rate limit. Loss that continues to the destination is more likely real path loss.',
          'Jitter is the average difference between consecutive RTTs. It matters for voice/video even when average latency looks acceptable.',
          'A path hash is a fingerprint of the responder sequence. Compare it across runs to see a route change; a single different hop can explain a latency shift.',
          'PMTUD: "fragmentation-needed" is a definite size ceiling; "timeout" above a size that works is a possible blackhole; small DF failure with non-DF success is "icmp-filtered".',
          'TCP timing: "refused" means the host answered but no service accepted the port; "timeout" is a filter/no reply; success gives SYN-to-SYN-ACK time, not ICMP RTT.',
        ],
      },
      { kind: 'heading', text: 'Choosing the right tool' },
      {
        kind: 'table',
        table: {
          headers: ['Symptom or question', 'First tool', 'Next step'],
          rows: [
            [
              'Is it up right now?',
              'Ping',
              'If 100% loss, run Path diagnostics MTR or TCP timing before declaring it down.',
            ],
            [
              'Where does the path stop?',
              'Traceroute or MTR',
              'If the destination answers but a middle hop is starred, treat the middle hop as filtered.',
            ],
            [
              'Is loss real or rate limiting?',
              'Pathping or MTR',
              'Compare the lossy hop with the next responding hop and the destination.',
            ],
            [
              'Ping fails but the web service works?',
              'TCP timing on 443/80/22',
              'Report ICMP filtering and attach the TCP result.',
            ],
            [
              'Small pings pass, large transfers fail?',
              'PMTUD',
              'If 1472 DF fails and 1200 DF passes, inspect VPN/MTU or the path blackhole.',
            ],
            [
              'Name fails but the IP answers?',
              'NSLookup',
              'Check DNS, search suffix and resolver; then test the IP directly.',
            ],
            [
              'Did the route change?',
              'MTR twice',
              'Compare path hashes, first differing hop and RTT change.',
            ],
          ],
        },
      },
      { kind: 'heading', text: 'Worked tool scenarios' },
      {
        kind: 'bullets',
        items: [
          'Intermittent loss: run Ping with 20 packets. If loss is 2-5%, run Pathping or MTR. If one middle hop shows loss and later hops are clean, record "apparent control-plane rate limit" rather than escalating a false outage.',
          'ICMP blocked: Ping times out, but TCP timing to 443 succeeds. The target is service-reachable; the evidence is an ICMP policy, not a dead host.',
          'MTU blackhole: PMTUD shows 1472 DF timeout, 1200 DF success, and non-DF success. Large packets are being dropped and ICMP errors are stripped; reduce the tunnel MTU or fix PMTUD.',
          'DNS vs network: NSLookup returns no address while the IP pings. The fault is name resolution, not routing.',
          'Web service down: TCP timing returns refused while ping succeeds. The host and path are up; the listener or firewall policy on that port is the problem.',
          'Route change: MTR path hashes differ and the first changed hop is upstream of the target. Attach both runs and their timestamps to the incident.',
        ],
      },
      { kind: 'heading', text: 'Tool limits and safe use' },
      {
        kind: 'bullets',
        items: [
          'Ping is capped at 20 requests. Traceroute/Pathping are capped at 30 hops; Pathping sends 4 probes per hop.',
          'The tool service permits 4 concurrent runs. Interactive path diagnostics have their own queue and deadline; a busy queue returns a readable 429 instead of hanging.',
          'ICMP tools need the worker to be allowed to send/receive ICMP. If the worker lacks that capability, the UI shows the error; do not treat it as a target failure.',
          'PMTUD is bounded to a small DF probe budget; IPv6 PMTUD is not enabled in this version.',
          'Do not use the tools as a port scanner. TCP timing is for a known service port on a monitored target; use the lowest probe count that answers the question.',
          'Record the target, time, result summary and any path hash in the ticket. Screenshots alone lose the exact status and timestamp.',
        ],
      },
      { kind: 'heading', text: 'Workflow 5: acknowledge an incident' },
      {
        kind: 'image',
        src: '/docs/screen-alerts.png',
        alt: 'Alerts page',
        caption: 'Alerts page with deduplicated incidents and the Acknowledge action.',
      },
      {
        kind: 'bullets',
        items: [
          'Open Alerts and filter to Firing.',
          'Read rule, target, severity, opened time, peak value and suppression state.',
          'Choose Acknowledge when you take ownership. This pauses automatic escalation.',
          'Run a path trace from Tools, then annotate your ticket with the incident ID and path hash.',
          'The incident resolves automatically after the clear window; the resolved row keeps the recovery summary.',
        ],
      },
      { kind: 'heading', text: 'Workflow 6: maintenance and recovery' },
      {
        kind: 'bullets',
        items: [
          'Put planned work in a maintenance window before changing a circuit; suppressed incidents still open but do not page.',
          'After the change, verify PulseMonitorDatabase and PulseMonitor services are Running.',
          'Check /healthz and the console live indicator, then confirm the first healthy samples.',
          'Do not close an incident manually; let the clear criteria resolve it so the history remains trustworthy.',
        ],
      },
    ],
  },
  {
    id: 'operations',
    title: '6. Technical Architecture, Configuration & Operations',
    blocks: [
      { kind: 'heading', text: 'Components' },
      {
        kind: 'bullets',
        items: [
          'React single-page application served by the local API process. It uses the live WebSocket for status and tool output.',
          'FastAPI application: authentication, host/target CRUD, import, history, alerts, tools and diagnostics.',
          'Windows monitor engine: scheduled ICMP/TCP/UDP probes, ingestion, rollups and alert evaluation.',
          'PostgreSQL 17: local database, bundled and managed by the PulseMonitorDatabase service.',
          'WinSW services: PulseMonitor (web/API/engine) and PulseMonitorDatabase (PostgreSQL).',
        ],
      },
      { kind: 'heading', text: 'Data and retention' },
      {
        kind: 'bullets',
        items: [
          'Raw probe samples and 1-minute rollups support the live dashboard and incident evidence.',
          '1-hour rollups are retained for long-term history; diagnostic trace runs and notification outbox rows have their own retention.',
          'Maintenance creates future partitions and removes expired rows. Run it on a schedule during a quiet window.',
          'Back up PostgreSQL with the installed pg_dump and keep at least one copy off the host.',
        ],
      },
      { kind: 'heading', text: 'Services and health' },
      {
        kind: 'bullets',
        items: [
          'Services: PulseMonitor and PulseMonitorDatabase, both Automatic and Running.',
          'Health endpoint: http://localhost:59698/healthz reports ready, database and engine.',
          'Application logs are under the PulseMonitor data directory; Windows Event Viewer records service start failures.',
          'If the UI loads but values stop, check the top-bar Live indicator and the PulseMonitor service before restarting PostgreSQL.',
        ],
      },
      { kind: 'heading', text: 'Security and change control' },
      {
        kind: 'bullets',
        items: [
          'Change the initial administrator password from Settings immediately after installation.',
          'Keep the web port on a trusted management network; do not expose it directly to the Internet.',
          'Record the version, SHA-256, installer source and approver for every upgrade.',
          'Take a database backup before upgrading and test the login and health endpoint afterwards.',
        ],
      },
      { kind: 'heading', text: 'Incident lifecycle' },
      {
        kind: 'paragraph',
        text: 'One open incident exists per deterministic rule/target/worker key. New evaluations update the same incident; a downstream incident can be suppressed and linked to its upstream parent. Acknowledgement pauses escalation. Notifications are written to an outbox with target, vantage, trigger value, links and quick actions. Delivery adapters are a separate later stage.',
      },
    ],
  },
  {
    id: 'troubleshooting',
    title: '7. Troubleshooting & FAQ',
    blocks: [
      {
        kind: 'table',
        table: {
          headers: ['Symptom', 'Likely cause', 'Action'],
          rows: [
            [
              'Login says password is not correct',
              'Stale password note or changed admin password',
              'Use the current administrator password; if unknown, reset it from an elevated shell with PulseMonitor.exe --set-admin-password --password-file.',
            ],
            [
              'UI opens but all values are stale',
              'WebSocket disconnected or engine stopped',
              'Check the Live indicator, then Services: PulseMonitor must be Running. Open /healthz.',
            ],
            [
              'Healthz says database false',
              'PostgreSQL service stopped or disk full',
              'Check PulseMonitorDatabase and free disk space; restart the database service, then PulseMonitor.',
            ],
            [
              'Traceroute shows only stars',
              'ICMP Time Exceeded filtered along the path',
              'Use Path diagnostics TCP timing/fallback; confirm the target is genuinely reachable by service.',
            ],
            [
              'CSV import says Field required',
              'Old client or file not selected',
              'Upgrade to 1.5.x; select the file again and confirm the request includes a multipart file.',
            ],
            [
              'Path diagnostics target list empty',
              'Version 2 targets not backfilled',
              'Run the v2 backfill during a maintenance window or create a target in Targets.',
            ],
            [
              'PMTUD all timeouts',
              'ICMP filtered or MTU blackhole',
              'Compare small DF and non-DF probes; if small non-DF works, the path is filtering ICMP errors.',
            ],
            [
              'Installer will not start',
              'No administrator approval',
              'Run as administrator and approve UAC; do not run a silent install without approval.',
            ],
          ],
        },
      },
      { kind: 'heading', text: 'FAQ' },
      {
        kind: 'bullets',
        items: [
          'Does PulseMonitor need Internet access? No for monitoring; it is self-hosted. Internet access is only needed to download releases or optional ASN enrichment.',
          'Can I monitor a host that blocks ICMP? Yes, add a TCP target on an open service port, or use TCP timing in Path diagnostics.',
          'Where are backups? Use the backup command documented in RELEASING.md and store the dump off-host.',
          'Can I expose the public page? It is read-only but reveals host names; publish it only on a trusted network or behind an authenticating reverse proxy.',
        ],
      },
    ],
  },
  {
    id: 'support',
    title: '8. Support & Contact Information',
    blocks: [
      { kind: 'heading', text: 'Support channels' },
      {
        kind: 'bullets',
        items: [
          'Project issues: https://github.com/intrex-digital/ping-monitor/issues',
          'Release downloads: https://github.com/intrex-digital/ping-monitor/releases',
          'Local administrator: the operator who installed the service and holds the administrator password.',
          'Operating hours: follow your organisation’s network operations rota; the product runs 24/7.',
        ],
      },
      { kind: 'heading', text: 'Escalation matrix' },
      {
        kind: 'table',
        table: {
          headers: ['Tier', 'Scope', 'Target response'],
          rows: [
            [
              'Tier 1 - Service desk',
              'Login, usability, password reset, basic host checks',
              'Within 4 business hours',
            ],
            [
              'Tier 2 - Network/systems',
              'Persistent probe failures, service/database errors, path evidence',
              'Within 8 business hours',
            ],
            [
              'Tier 3 - Engineering',
              'Complete outage, data corruption, security incident',
              'Within 1 hour',
            ],
          ],
        },
      },
      {
        kind: 'note',
        text: 'When raising an issue include the version, /healthz output, service states, the affected target, a screenshot and the latest trace/job ID. Never include the administrator password or database credentials.',
      },
    ],
  },
]

export const BN_SECTIONS: readonly DocSection[] = [
  {
    id: 'overview',
    title: '১. ডকুমেন্ট পরিচিতি ও সারসংক্ষেপ',
    blocks: [
      {
        kind: 'paragraph',
        text: 'PulseMonitor একটি স্ব-হোস্টেড Windows নেটওয়ার্ক মনিটরিং অ্যাপ্লিকেশন। এটি নিয়মিত ICMP, TCP ও UDP প্রোব চালায়, ফলাফল স্থানীয় PostgreSQL ডেটাবেসে রাখে এবং পাবলিক স্ট্যাটাস পেজ, কনসোল, টার্গেট, অ্যালার্ট, লগ ও নেটওয়ার্ক টুলস একই ওয়েব ইন্টারফেসে দেখায়।',
      },
      {
        kind: 'table',
        table: {
          headers: ['বিবরণ', 'তথ্য'],
          rows: [
            ['টুলের নাম', 'PulseMonitor'],
            ['বর্তমান ভার্সন', DOC_VERSION],
            ['প্রকাশের তারিখ', '১৯ ডিসেম্বর ২০২৬'],
            ['ডকুমেন্টের অবস্থা', 'চালু'],
            ['দায়িত্বপ্রাপ্ত দল', 'PulseMonitor ইঞ্জিনিয়ারিং দল'],
          ],
        },
      },
      { kind: 'heading', text: 'উদ্দেশ্য' },
      {
        kind: 'paragraph',
        text: 'এই টুল তিনটি প্রশ্নের উত্তর দেয়: হোস্টটি এখন পাওয়া যাচ্ছে কি না, সময়ের সাথে পথের মান কেমন, এবং সমস্যাটি কেন হয়েছে? এটি আপটাইম ইতিহাস, লস ও লেটেন্সি, ইনসিডেন্ট এবং প্রয়োজনীয় ডায়াগনস্টিক একসাথে দেখায়, যাতে ব্যবহারকারী আলাদা টুলে না গিয়ে সিদ্ধান্ত নিতে পারেন।',
      },
      { kind: 'heading', text: 'কাদের জন্য তৈরি' },
      {
        kind: 'bullets',
        items: [
          'সাধারণ ব্যবহারকারী ও হেল্পডেস্ক: পাবলিক স্ট্যাটাস দেখা, ইনসিডেন্ট অ্যাকনলেজ করা এবং প্রাথমিক তথ্য সংগ্রহ করা।',
          'নেটওয়ার্ক ও সিস্টেম অ্যাডমিন: হোস্ট যোগ করা, ইন্টারভাল ঠিক করা, CSV ইমপোর্ট এবং পাথ ডায়াগনস্টিক চালানো।',
          'কারিগরি দল: Windows সার্ভিস, PostgreSQL, ব্যাকআপ ও আপগ্রেড রক্ষণাবেক্ষণ করা।',
        ],
      },
      {
        kind: 'note',
        text: 'PulseMonitor বিশ্বস্ত ম্যানেজমেন্ট নেটওয়ার্কের জন্য। কনসোলে ইউজারনেম ও পাসওয়ার্ড লাগে; 2FA চালু থাকলে আলাদা স্ক্রিনে অথেনটিকেটর কোড দিতে হয়। পাবলিক পেজ শুধু পড়ার জন্য এবং হোস্টের নাম ও বর্তমান অবস্থা দেখায়।',
      },
    ],
  },
  {
    id: 'requirements',
    title: '২. সিস্টেম রিকোয়ারমেন্ট ও পূর্বশর্ত',
    blocks: [
      {
        kind: 'heading',
        text: 'হার্ডওয়্যার ও অপারেটিং সিস্টেম',
      },
      {
        kind: 'table',
        table: {
          headers: ['বিষয়', 'সর্বনিম্ন', 'প্রস্তাবিত'],
          rows: [
            ['অপারেটিং সিস্টেম', 'Windows 10/11 x64', 'Windows 11 x64, হালনাগাদ'],
            ['প্রসেসর', '২ কোর, ২.০ GHz', '৪ কোর'],
            ['র‍্যাম', '৪ জিবি', '৮ জিবি'],
            ['খালি ডিস্ক', '১ জিবি + ডেটাবেস বৃদ্ধি', 'দীর্ঘ সংরক্ষণের জন্য ২০ জিবি বা বেশি'],
            ['ডিসপ্লে', '১২৮০ x ৭২০', '১৯২০ x ১০৮০'],
          ],
        },
      },
      { kind: 'heading', text: 'সফটওয়্যার ও নেটওয়ার্ক' },
      {
        kind: 'bullets',
        items: [
          'Microsoft Edge, Google Chrome অথবা Mozilla Firefox-এর হালনাগাদ ভার্সন।',
          'ইনস্টল বা আপগ্রেডের জন্য অ্যাডমিনিস্ট্রেটর অনুমতি।',
          'ডিফল্ট ওয়েব পোর্ট TCP 59698; PostgreSQL শুধু স্থানীয় মেশিনে চলে।',
          'মনিটর করা টার্গেটে ICMP echo এবং TCP/UDP প্রোবের আউটবাউন্ড অনুমতি।',
          'ট্রেসারুট/MTR-এর জন্য ICMP Time Exceeded দরকার; কিছু রাউটার এটি ফিল্টার করে।',
        ],
      },
      { kind: 'heading', text: 'অ্যাকাউন্ট ও অনুমতি' },
      {
        kind: 'bullets',
        items: [
          'নতুন ইনস্টলেশনে তৈরি করা অ্যাডমিন ইউজারনেম ও পাসওয়ার্ড; আপগ্রেডে আগের ইউজারনেম রাখা হয়।',
          'Windows Services বা elevated PowerShell-এ প্রবেশ।',
          'আলাদা ড্রাইভ বা সুরক্ষিত শেয়ারে PostgreSQL ব্যাকআপ রাখার জায়গা।',
        ],
      },
    ],
  },
  {
    id: 'installation',
    title: '৩. ইনস্টলেশন ও সেটআপ গাইড',
    blocks: [
      {
        kind: 'image',
        src: '/docs/screen-login.png',
        alt: 'PulseMonitor লগইন স্ক্রিন',
        caption: 'নতুন ইনস্টলেশনের লগইন স্ক্রিন।',
      },
      {
        kind: 'image',
        src: '/docs/screen-login-2fa.png',
        alt: 'PulseMonitor দুই-ধাপ যাচাইকরণ স্ক্রিন',
        caption: '2FA চালু থাকলেই শুধু অথেনটিকেটর কোডের এই ধাপটি দেখা যায়।',
      },
      { kind: 'heading', text: 'ইনস্টল বা আপগ্রেড' },
      {
        kind: 'bullets',
        items: [
          'GitHub Releases পেজ থেকে PulseMonitor-Setup.exe ডাউনলোড করুন।',
          'চালানোর আগে প্রকাশিত SHA-256 চেকসামের সাথে মিলিয়ে নিন।',
          'ইনস্টলারে right-click করে Run as administrator নির্বাচন করুন এবং UAC অনুমোদন করুন।',
          'বিশেষ কারণে না হলে ডিফল্ট ইনস্টলেশন ফোল্ডার রাখুন।',
          'ইনস্টলার PulseMonitor ও PulseMonitorDatabase সার্ভিস তৈরি করে, PostgreSQL প্রস্তুত করে, self-signed TLS সার্টিফিকেট তৈরি করে এবং HTTPS-এ ওয়েব UI চালু করে।',
          'নতুন ইনস্টলেশনে প্রথম অ্যাডমিনের ইউজারনেম ও পাসওয়ার্ড তৈরি করুন; আপগ্রেডে আগের ইউজারনেম থাকবে।',
          'https://localhost:59698/ খুলে ইউজারনেম ও পাসওয়ার্ড দিয়ে লগইন করুন। 2FA চালু থাকলে পরের স্ক্রিনে অথেনটিকেটর কোড দিন।',
        ],
      },
      { kind: 'heading', text: 'ইনস্টলেশন যাচাই' },
      {
        kind: 'bullets',
        items: [
          'http://localhost:59698/healthz খুলুন। status ready, database true ও engine true থাকা উচিত।',
          'Services-এ PulseMonitor ও PulseMonitorDatabase Running এবং Automatic কি না দেখুন।',
          'PowerShell-এ চালান: & "C:\\Program Files\\PulseMonitor\\PulseMonitor\\PulseMonitor.exe" --version',
          'ভার্সন ইনস্টলার ও রিলিজ নোটের সাথে মিলতে হবে।',
        ],
      },
      {
        kind: 'note',
        text: 'আপগ্রেড ডেটাবেস সংরক্ষণ করে। বড় আপগ্রেডের আগে ব্যাকআপ নিন; লগইন সমস্যা সমাধানে PostgreSQL data ফোল্ডার মুছবেন না।',
      },
    ],
  },
  {
    id: 'ui',
    title: '৪. ইউজার ইন্টারফেস (UI) পরিচিতি',
    blocks: [
      {
        kind: 'image',
        src: '/docs/screen-public.png',
        alt: 'পাবলিক স্ট্যাটাস পেজ',
        caption: 'পাবলিক স্ট্যাটাস পেজ: সবাই দেখতে পারে, পরিবর্তন করা যায় না।',
      },
      {
        kind: 'table',
        table: {
          headers: ['স্ক্রিন / অংশ', 'বিবরণ', 'প্রধান কাজ'],
          rows: [
            [
              'টপ বার',
              'সব পেজের উপরের নেভিগেশন, থিম, মনিটরিং সার্ভিস টগল ও লাইভ সংযোগের অবস্থা।',
              'Public, Console, Targets, Alerts, Logs, Docs, Settings, Tools-এ যাওয়া; মনিটরিং চালু/বন্ধ ও সাইন আউট।',
            ],
            [
              'Public',
              'সবার জন্য read-only স্ট্যাটাস পেজ।',
              'হোস্টের বর্তমান অবস্থা দেখা; কোনো পরিবর্তন নয়।',
            ],
            [
              'Console',
              'মূল অপারেটর ড্যাশবোর্ড (1.x হোস্ট ইঞ্জিন)।',
              'এক বা একাধিক হোস্ট যোগ ("Add more"), সম্পাদন, মুছে ফেলা, CSV ইমপোর্ট/এক্সপোর্ট, রিসেট ও লাইভ লস/লেটেন্সি দেখা।',
            ],
            [
              'Targets',
              'প্রোটোকল, পোর্ট ও ইন্টারভালসহ v2 টার্গেট তালিকা।',
              'টার্গেট তৈরি বা Console তালিকা থেকে নির্বাচন, স্টেট, রোলআপ ও স্যাম্পল দেখা।',
            ],
            [
              'IP Address Management',
              'APNIC ও upstream ব্লক, customer, subnet allocation, assignment history, address record, utilization ও IANA reference-সহ ISP IP inventory।',
              'Source/customer রেকর্ড, quarantine-সহ assign/release, split/resize/merge preview, bulk import, IP search ও exportable report।',
            ],
            [
              'Alerts',
              'চলমান ও সমাধান হওয়া ইনসিডেন্ট।',
              'ফিল্টার, অ্যাকনলেজ, সাপ্রেশন ও এসকেলেশন দেখা।',
            ],
            ['Logs', 'আউটেজ স্টেট পরিবর্তনের ইতিহাস।', 'হোস্ট ও open/closed অবস্থা দিয়ে ফিল্টার।'],
            [
              'Tools',
              '১৫টি নেটওয়ার্ক ও লুকআপ টুলসহ গ্রুপ করা টুল সুইচার।',
              'Ping, Traceroute, Pathping, Path diagnostics, DNS, MX, NSLookup, IP, Domain Whois, BGP, MAC, SNTP ও Port scan চালানো এবং CSV/JSON এক্সপোর্ট।',
            ],
            [
              'Docs',
              'এই দ্বিভাষিক টেকনিক্যাল ও অপারেশন ম্যানুয়াল।',
              'English/বাংলা বদল, সেকশনে যাওয়া, প্রিন্ট/PDF।',
            ],
            [
              'Settings',
              'মনিটরিং, লুকআপ প্রাইভেসি/রিজলভার ও নিরাপত্তা সেটিংস।',
              'টাইমিং প্রিসেট, এক্সটার্নাল লুকআপ, SNTP/MX রিজলভার, IPinfo টোকেন, সার্ভিস টগল ও পাসওয়ার্ড পরিবর্তন।',
            ],
          ],
        },
      },
      { kind: 'heading', text: 'স্ট্যাটাসের রং' },
      {
        kind: 'bullets',
        items: [
          'Up: রিপ্লাই আসছে এবং লস নির্ধারিত সীমার মধ্যে।',
          'Degraded/Warning: রিপ্লাই আসছে কিন্তু লস বা লেটেন্সি বেশি।',
          'Down: পরপর প্রোব ব্যর্থ; ইনসিডেন্ট দেখুন ও ট্রেস চালান।',
          'Unknown: সাম্প্রতিক স্যাম্পল নেই, ইঞ্জিন বন্ধ বা টার্গেট এখনো প্রোব হয়নি।',
        ],
      },
      { kind: 'heading', text: 'IP Address Management' },
      {
        kind: 'image',
        src: '/docs/screen-ipam-prefixes.png',
        alt: 'IPAM managed prefix inventory',
        caption: 'Containment hierarchy-সহ managed IPv4/IPv6 block এবং subnet allocation actions।',
      },
      {
        kind: 'paragraph',
        text: 'Manage → IP Address Management খুলুন। Managed prefixes-এ APNIC বা upstream provider থেকে পাওয়া address space রাখুন। ISP manager tab-এ customer, source provenance, assignment history, bulk import, operations ও report আছে। IANA workspace কেবল protocol reference; এটি আপনার public allocation-এর তালিকা নয়।',
      },
      {
        kind: 'bullets',
        items: [
          'Root block-এ CIDR, VRF, source/reference, তারিখ ও site/VLAN রাখুন। ISP manager → Source blocks-এ APNIC/upstream ধরন, provider, contract, netname, received date ও return date দিন।',
          'Customer contact ও account code রাখুন। Prefix assign করার সময় start date, assignment type, order reference এবং customer gateway-এর monitoring target যুক্ত করা যায়।',
          'Release করলে assignment শেষ হয় এবং configurable quarantine শুরু হয় (default ৯০ দিন)। Prefix retirement ও address-record release history রাখে; hard delete করে না।',
          'খালি aligned subnet allocate/split, compatible prefix resize/merge এবং route summarize করুন। Confirm করার আগে exact CIDR preview দেখুন; execute করার সময় server আবার live state যাচাই করে।',
          'Bulk importer CSV, TSV, text, XLS, XLSX ও ODS stage করে। Row error দেখুন, invalid row skip বা source ঠিক করে তারপর commit করুন। পরবর্তী record নির্ভরশীল হলে committed batch undo করা যায় না।',
          'Address row page-এ তৈরি হয়; বিশাল IPv6 range database-এ materialize হয় না। DNS, ব্যবহার, device/interface/MAC, owner, location, site, target, ticket, dates ও custom string field রাখা যায়।',
          'Exact-IP search-এ containing prefix ও assignment history দেখা যায়। Block/customer/provider/return-obligation report CSV/PDF হয়; APNIC export শুধু review draft।',
          'Monitoring saved date ও utilization থেকে expiry/capacity warning দেয়। এটি সব IP probe করে না এবং email notification পাঠায় না।',
          'IANA sync দুই family-র official registry validate করে তারপর snapshot বদলায়। Special-purpose range managed ISP prefix হিসেবে import হয় না।',
        ],
      },
      {
        kind: 'image',
        src: '/docs/screen-ipam-assignments.png',
        alt: 'Customer prefix assignment and history',
        caption: 'Customer assignment, gateway target, effective date ও release history।',
      },
      {
        kind: 'image',
        src: '/docs/screen-ipam-addresses.png',
        alt: 'Paginated address records',
        caption: 'Generated address page, exact IP search ও recorded address metadata।',
      },
      {
        kind: 'image',
        src: '/docs/screen-ipam-import.png',
        alt: 'IPAM import validation preview',
        caption: 'Commit করার আগে row-level validation-সহ staged import preview।',
      },
      {
        kind: 'image',
        src: '/docs/screen-ipam-monitoring.png',
        alt: 'IPAM capacity monitoring',
        caption: 'Configured threshold ও saved metadata থেকে expiry/utilization alert।',
      },
      {
        kind: 'note',
        text: 'একই VRF-এ sibling overlap করা যাবে না; child prefix parent-এর ভেতরে থাকতে হবে। Free space গণনা করে দেখানো হয়, আগে থেকে তৈরি নয়। Viewer account শুধু পড়তে পারে।',
      },
    ],
  },
  {
    id: 'workflows',
    title: '৫. ধাপে ধাপে ব্যবহারবিধি',
    blocks: [
      {
        kind: 'heading',
        text: 'কাজ ১: লগইন ও সামগ্রিক অবস্থা দেখা',
      },
      {
        kind: 'bullets',
        items: [
          'অ্যাপ্লিকেশন URL খুলে লগইন করুন।',
          'টপ বারে Live দেখাচ্ছে কি না দেখুন। Offline মানে WebSocket আবার সংযোগ করছে এবং মান পুরনো হতে পারে।',
          'Console-এ লাল বা warning কার্ডগুলো দেখুন।',
          'Alerts খুলে দেখুন ঘটনাটি ইতিমধ্যে ইনসিডেন্ট কি না; দায়িত্ব নিলে অ্যাকনলেজ করুন।',
        ],
      },
      {
        kind: 'heading',
        text: 'কাজ ২: নতুন হোস্ট যোগ বা সম্পাদনা',
      },
      {
        kind: 'image',
        src: '/docs/screen-targets.png',
        alt: 'টার্গেট পেজ',
        caption: 'প্রোটোকল, পোর্ট, ইন্টারভাল ও অ্যালার্ট প্রোফাইলসহ Targets পেজ।',
      },
      {
        kind: 'bullets',
        items: [
          'Console-এ Add host ক্লিক করুন, অথবা একসাথে একাধিক ডিভাইস যোগ করতে ডায়ালগের ভেতরে Add more চাপুন।',
          'Targets-এ Add target ক্লিক করে নিজে লিখুন অথবা "Pick from Console device list" থেকে Console-এর ডিভাইস নির্বাচন করুন।',
          'ICMP, TCP বা UDP নির্বাচন করুন। TCP/UDP-তে পোর্ট লাগবে; ICMP-তে নয়।',
          'ইন্টারভাল (কমপক্ষে ১০০০ ms) ও টাইমআউট দিন। WAN-এর জন্য ৫০০০ ms ও ১০০০ ms দিয়ে শুরু করুন।',
          'অ্যালার্ট প্রোফাইল নির্বাচন করুন: default, clean/low jitter বা noisy WAN/wireless। প্রয়োজন ছাড়া override দেবেন না।',
          'সেভ করে এক ইন্টারভালের মধ্যে প্রথম স্যাম্পল আসছে কি না দেখুন।',
        ],
      },
      {
        kind: 'heading',
        text: 'কাজ ৩: CSV থেকে হোস্ট ইমপোর্ট',
      },
      {
        kind: 'bullets',
        items: [
          'UTF-8 CSV তৈরি করুন; হেডার: name,address,group,notes।',
          'Console-এ Import নির্বাচন করুন।',
          'ফাইল নির্বাচন করুন এবং preview দেখুন: valid, invalid ও duplicate আলাদা দেখায়।',
          'নিশ্চিত করুন, তারপর হোস্ট তালিকা দেখুন। ভুল row ঠিক করে শুধু সেগুলো আবার ইমপোর্ট করুন।',
        ],
      },
      {
        kind: 'heading',
        text: 'কাজ ৪: নেটওয়ার্ক টুল চালানো',
      },
      {
        kind: 'image',
        src: '/docs/screen-tools.png',
        alt: 'নেটওয়ার্ক টুলস পেজ',
        caption: 'Tools পেজ: ১৫টি নেটওয়ার্ক ও লুকআপ টুলসহ গ্রুপ করা সুইচার।',
      },
      {
        kind: 'bullets',
        items: [
          'Tools খুলে সাইডবার সুইচার থেকে ক্যাটাগরি বেছে নিন (Connectivity, DNS & Mail, Address & Routing, Time & Security)।',
          'প্রতিটি টুল নিজের সর্বশেষ ফলাফল সংরক্ষণ করে, KPI কার্ড দেখায় এবং JSON কপি বা CSV এক্সপোর্ট করতে দেয়।',
          'ফলাফল টেবিলের ভেতরের পিভট বাটন (IP, Ping, DNS, Graph ASxxxx) দিয়ে সরাসরি পরবর্তী টুলে যান।',
          'এক্সটার্নাল লুকআপ (DNS, MX, SNTP পুল, IPinfo, RDAP, BGP, What is my IP, IP blacklist ও রিমোট Port Scan) ডিফল্টভাবে বন্ধ থাকে; Settings → Lookup tools থেকে চালু করুন।',
        ],
      },
      {
        kind: 'heading',
        text: 'টুল রেফারেন্স: কোন টুল কী উত্তর দেয়',
      },
      {
        kind: 'table',
        table: {
          headers: ['টুল', 'কেন দরকার', 'কী দিতে হবে', 'ফলাফলে কী দেখবেন'],
          rows: [
            [
              'Ping',
              'একটি ঠিকানা এখন পাওয়া যাচ্ছে কি না এবং লেটেন্সি কত।',
              'ঠিকানা বা হোস্টনেম; প্যাকেট সংখ্যা (১–২০)।',
              'KPI সারসংক্ষেপ, প্রতি প্যাকেটের reply/timeout, RTT বার, loss, min/avg/max, jitter ও ICMP status।',
            ],
            [
              'Traceroute',
              'পথ এবং কোন হপে ফরওয়ার্ডিং থেমেছে তা দেখা।',
              'ঠিকানা বা হোস্টনেম।',
              'হপ, responder (IP পিভটসহ), RTT বার, ICMP status ও বিস্তারিত।',
            ],
            [
              'Pathping',
              'প্রতিটি হপে বারবার প্রোব দিয়ে লস ও লেটেন্সি মাপা।',
              'ঠিকানা বা হোস্টনেম।',
              'Sent/received, loss % বার, min/avg/max/last RTT, jitter ও status।',
            ],
            [
              'Path diagnostics (MTR / PMTUD / TCP)',
              'সংরক্ষিত টার্গেটে MTR পাথ হ্যাশ/ASN, DF Path MTU বা TCP SYN-to-SYN-ACK সময় মাপা।',
              'সংরক্ষিত Target (এবং TCP timing-এর জন্য পোর্ট)।',
              'হপ টেবিল (rate-limit ব্যাজসহ), Path MTU শ্রেণি বা SYN-to-SYN-ACK সময়।',
            ],
            [
              'DNS lookup',
              'A, AAAA, MX, NS, TXT, CNAME, SOA, PTR, SRV, CAA বা ALL রেকর্ড দেখা।',
              'ডোমেইন (বা PTR-এর জন্য IP), রেকর্ড টাইপ এবং রিজলভার প্রিসেট।',
              'রেকর্ড টাইপ/টেক্সট ফিল্টার, TTL, রিজলভার ও সেকেন্ডারি ফলব্যাক তথ্য।',
            ],
            [
              'MX lookup',
              'প্রাইমারি → সেকেন্ডারি রিজলভার ফলব্যাকসহ মেইল এক্সচেঞ্জার দেখা।',
              'ডোমেইন নাম।',
              'মেইল এক্সচেঞ্জার preference, হোস্টনেম (DNS/Ping পিভটসহ) ও TTL।',
            ],
            [
              'NSLookup',
              'অপারেটিং সিস্টেম রিজলভার দিয়ে দ্রুত IPv4 ঠিকানা দেখা।',
              'হোস্টনেম।',
              'IPv4 ঠিকানা (IP/Ping পিভটসহ) ও lookup সময়।',
            ],
            [
              'IP lookup',
              'লোকাল স্কোপ, IPinfo Lite/Free জিও/ASN, RDAP/port-43 এবং অফলাইন GeoIP একসাথে দেখা।',
              'IPv4/IPv6 ঠিকানা বা হোস্টনেম।',
              'স্কোপ, হোস্টনেম, শহর/দেশ, স্থানাঙ্ক, ASN, প্রতিষ্ঠান, CIDR ও উৎস।',
            ],
            [
              'What is my IP',
              'PulseMonitor সার্ভার থেকে ইন্টারনেটে যাওয়ার সময় ব্যবহৃত পাবলিক IPv4 ও IPv6 ঠিকানা দেখা।',
              'কোনো ইনপুট নয়; Detect server IP চাপুন।',
              'প্রতি address family-র ঠিকানা, উৎস ও সময়। দুই family আলাদাভাবে পরীক্ষা হয়; একটি ব্যর্থ হলেও অন্যটির ফল থাকে।',
            ],
            [
              'IP blacklist',
              'SpamCop SCBL ও PSBL DNS blocklist-এ পাবলিক IP ঠিকানা পরীক্ষা।',
              'পাবলিক IPv4 বা IPv6 ঠিকানা; সার্ভার IP ফলাফলের Check blacklist পিভটও ব্যবহার করতে পারেন।',
              'প্রতি উৎসে Listed, Not listed, Unsupported বা Unavailable; response code ও resolver দেখায়। বর্তমান উৎসগুলো শুধু IPv4 সমর্থন করে।',
            ],
            [
              'Domain Whois',
              'IANA RDAP বুটস্ট্র্যাপ ও port-43 ফলব্যাকের মাধ্যমে ডোমেইন রেজিস্ট্রেশন দেখা।',
              'ডোমেইন নাম।',
              'রেজিস্ট্রার, রেজিস্ট্র্যান্ট, তৈরি/আপডেট/মেয়াদ ও নেমসার্ভার।',
            ],
            [
              'BGP information',
              'ASN তথ্য, ইন্টারঅ্যাকটিভ IPv4/IPv6 গ্রাফ, প্রিফিক্স, পিয়ার ও WHOIS দেখা।',
              'AS নম্বর (যেমন AS15169) ও ভিউ।',
              'ইন্টারঅ্যাকটিভ SVG গ্রাফ (হোভার টুলটিপে ASN + বিবরণ, রোল ফিল্টার, জুম) এবং বিবরণসহ Prefixes/Peers টেবিল।',
            ],
            [
              'MAC vendor',
              'অফলাইন IEEE OUI (MA-L/MA-M/MA-S) ভেন্ডর খোঁজা; মেশিন থেকে কিছু বাইরে যায় না।',
              'MAC ঠিকানা।',
              'ভেন্ডরের নাম, প্রিফিক্স দৈর্ঘ্য ও রেজিস্ট্রি।',
            ],
            [
              'SNTP time check',
              '১০টি NTP পুল প্রতিষ্ঠান বা কনফিগার করা সার্ভার থেকে read-only সময় যাচাই।',
              'NTP পুল প্রতিষ্ঠান (যেমন pool.ntp.org, Google, Cloudflare) বা কনফিগার করা সার্ভার।',
              'Server, Endpoint IP, Network Time, Local Start/End Time, Delay, Offset ও Stratum।',
            ],
            [
              'Port scanner',
              'শুধুমাত্র অনুমোদিত হোস্টে সীমিত TCP connect স্ক্যান (সর্বোচ্চ ১০০ পোর্ট)।',
              'টার্গেট ও পোর্ট বা প্রিসেট (common, web, mail)।',
              'Open/Closed/Filtered KPI, স্টেট ফিল্টার ও পোর্টপ্রতি RTT।',
            ],
          ],
        },
      },
      {
        kind: 'heading',
        text: 'What is my IP: সার্ভারের egress ঠিকানা',
      },
      {
        kind: 'paragraph',
        text: 'এই টুল PulseMonitor চালানো মেশিনের পাবলিক ঠিকানা দেখায়—কনসোল দেখা ব্রাউজার বা ওয়ার্কস্টেশনের ঠিকানা নয়। এটি ipify-এর IPv4 ও IPv6 endpoint-এ আলাদা HTTPS অনুরোধ করে। সার্ভারের NAT egress, outbound firewall পরিবর্তন বা IPv6 সংযোগ যাচাইয়ে এটি কাজে লাগে।',
      },
      {
        kind: 'image',
        src: '/docs/screen-what-is-my-ip.png',
        alt: 'PulseMonitor সার্ভারের egress ঠিকানাসহ What is my IP টুল',
        caption:
          'শুধু উদাহরণ ডেটা (documentation-এর জন্য সংরক্ষিত IP range); দুই address family আলাদাভাবে পরীক্ষা হয়।',
      },
      {
        kind: 'bullets',
        items: [
          'Tools → Address & Routing → What is my IP খুলে Detect server IP চাপুন।',
          'IPv4 ও IPv6 আলাদা পরীক্ষা হয়। IPv6 না চললেও IPv4 ফলাফল থাকে; ফলাফলটি partial হিসেবে চিহ্নিত হয়।',
          'ঠিকানার পাশের Check blacklist ব্যবহার করে সরাসরি IP blacklist টুলে যান।',
          'Settings → Lookup tools-এ External lookups চালু এবং PulseMonitor host থেকে api.ipify.org ও api6.ipify.org-এ outbound HTTPS দরকার।',
          'দেখানো ঠিকানাটি NAT, VPN, proxy বা gateway পেরিয়ে সার্ভারের পর্যবেক্ষিত internet egress; এটি local interface তালিকা নয় এবং browser visitor-এর IP দেখায় না।',
        ],
      },
      {
        kind: 'heading',
        text: 'IP blacklist: DNS blocklist পরীক্ষা',
      },
      {
        kind: 'paragraph',
        text: 'এই টুল হাতে দেওয়া পাবলিক IP-এর reverse DNS query SpamCop SCBL ও PSBL-এ পরীক্ষা করে। এটি নির্দিষ্ট সময়ের একটি lookup; পূর্ণ reputation verdict নয় এবং কোনো mail service ঠিকানাটি block করবে তার নিশ্চয়তাও নয়।',
      },
      {
        kind: 'image',
        src: '/docs/screen-ip-blacklist.png',
        alt: 'প্রতি DNSBL provider-এর ফলাফলসহ IP blacklist টুল',
        caption:
          'শুধু উদাহরণ ডেটা—provider-এর status mock, live listing নয়। প্রতিটি provider আলাদা দেখানো হয়, যাতে listing, clean response, unsupported family ও failure গুলিয়ে না যায়।',
      },
      {
        kind: 'bullets',
        items: [
          'Tools → Time & Security → IP blacklist খুলুন। পাবলিক IPv4 বা IPv6 দিন, অথবা What is my IP ফলাফলের Check blacklist পিভট ব্যবহার করুন।',
          'Private, loopback, link-local, multicast ও অন্যান্য non-public ঠিকানায় DNSBL query পাঠানোর আগেই অনুরোধ প্রত্যাখ্যান করা হয়।',
          'Listed মানে provider এক বা একাধিক DNSBL answer record দিয়েছে। Not listed মানে queried zone-এ listing পাওয়া যায়নি (NXDOMAIN-সহ)।',
          'Unavailable মানে DNS query ব্যর্থ বা resolver/provider নির্ভরযোগ্য উত্তর দিতে পারেনি। Unsupported মানে address family provider সমর্থন করে না; বর্তমানে দুইটি DNSBL-ই শুধু IPv4 সমর্থন করে।',
          'Reversed IP query name configured DNS resolver ও DNSBL zone-এ পাঠানো হয়। Settings থেকে resolver কনফিগার করুন; resolver ও provider query দেখতে পারে।',
          'Settings → Lookup tools-এ External lookups চালু করুন। অ্যাপ শুধু নামযুক্ত দুইটি source query করে, স্বাভাবিক per-client lookup limit মানে এবং ফলাফলে provider documentation দেয়।',
          'Clean ফলাফল ঠিকানাটি সুনামসম্পন্ন—এমন নিশ্চয়তা নয়। তালিকার আপডেট, মানদণ্ড ও false positive হতে পারে; ব্যবস্থা নেওয়ার আগে provider-এর কাছে যাচাই করুন।',
        ],
      },
      {
        kind: 'heading',
        text: 'এই টুলগুলো কেন দরকার',
      },
      {
        kind: 'bullets',
        items: [
          'Ping শুধু বলে ঠিকানাটি উত্তর দিচ্ছে কি না; কোন হপ বা সার্ভিস ব্যর্থ তা বলে না।',
          'Traceroute লোকাল নেটওয়ার্ক, ISP, ট্রানজিট ও গন্তব্য আলাদা করে। একটি হপ ব্যর্থ দেখালেও সেটি control-plane ফিল্টার হতে পারে, পুরো লিংক ডাউন নয়।',
          'Pathping ও MTR বারবার প্রোব পাঠায়, তাই একটি প্যাকেট হারালেই ভুল সিদ্ধান্ত হয় না। probable rate-limit flag রাউটারের নিজের রিপ্লাই কম দেখানো এবং সত্যিকারের লস আলাদা করতে সাহায্য করে।',
          'NSLookup নাম ব্যর্থতা DNS না রিচেবিলিটি তা প্রমাণ করে। TCP timing ICMP ব্লক থাকলেও সার্ভিস পোর্ট কাজ করছে কি না দেখায়।',
          'PMTUD "ছোট ping কাজ করে, বড় ফাইল ব্যর্থ" সমস্যার প্যাকেট-সাইজ সীমা খুঁজে দেয়।',
          'এই টুলগুলোর ফল ইনসিডেন্টে প্রমাণ হিসেবে থাকে: টার্গেট, worker, সময়, status, path hash ও সারসংক্ষেপ।',
        ],
      },
      {
        kind: 'heading',
        text: 'ফলাফল কীভাবে পড়বেন',
      },
      {
        kind: 'bullets',
        items: [
          'আগে সারসংক্ষেপ, তারপর আলাদা row দেখুন। "Finished" শুধু রান শেষ হয়েছে বোঝায়; সফলতা নয়।',
          'Reply = উত্তর এসেছে। Timeout = নির্ধারিত সময়ে কিছু আসেনি। Error = স্থানীয় বা ICMP error; status ও error লেখাটি পড়ুন।',
          'Traceroute/Pathping-এ একটি হপে তারা কিন্তু গন্তব্য উত্তর দিচ্ছে - এটি সাধারণত ওই হপের ICMP ফিল্টার/rate limit, প্রমাণ নয় যে হপটি ইউজার ট্রাফিক ফেল করছে।',
          'হপ k-তে লস কিন্তু হপ k+1-এ শূন্য লস হলে probable rate limit ধরা হয়। লস গন্তব্য পর্যন্ত চললে সেটি সত্যিকারের path loss হওয়ার সম্ভাবনা বেশি।',
          'Jitter হলো পরপর RTT-এর গড় পার্থক্য। অডিও/ভিডিওর জন্য গড় লেটেন্সি ঠিক থাকলেও jitter গুরুত্বপূর্ণ।',
          'Path hash হলো responder ক্রমের fingerprint। দুই রানের hash তুলনা করলে route change বোঝা যায়; একটি হপ বদলালেই লেটেন্সি বদলাতে পারে।',
          'PMTUD: "fragmentation-needed" নিশ্চিত সাইজ সীমা; যে সাইজ কাজ করে তার উপরে "timeout" সম্ভাব্য blackhole; ছোট DF ব্যর্থ কিন্তু non-DF সফল হলে "icmp-filtered"।',
          'TCP timing: "refused" মানে হোস্ট উত্তর দিয়েছে কিন্তু ওই পোর্টে সার্ভিস নেই; "timeout" মানে ফিল্টার/নো রিপ্লাই; সফল হলে SYN-to-SYN-ACK সময় পাওয়া যায়, ICMP RTT নয়।',
        ],
      },
      {
        kind: 'heading',
        text: 'সঠিক টুল বেছে নেওয়া',
      },
      {
        kind: 'table',
        table: {
          headers: ['সমস্যা বা প্রশ্ন', 'প্রথম টুল', 'পরের ধাপ'],
          rows: [
            [
              'এখন আপ আছে কি?',
              'Ping',
              '১০০% loss হলে মৃত ঘোষণার আগে Path diagnostics MTR বা TCP timing চালান।',
            ],
            [
              'পথ কোথায় থেমেছে?',
              'Traceroute বা MTR',
              'গন্তব্য উত্তর দিলে মাঝের তারা হপকে filtered ধরুন।',
            ],
            [
              'লস সত্যি না rate limit?',
              'Pathping বা MTR',
              'লসযুক্ত হপ, পরের উত্তরদাতা হপ ও গন্তব্য তুলনা করুন।',
            ],
            [
              'Ping ব্যর্থ কিন্তু ওয়েব সার্ভিস চলে?',
              'TCP timing 443/80/22',
              'ICMP filtering রিপোর্ট করুন এবং TCP ফল সংযুক্ত করুন।',
            ],
            [
              'ছোট ping চলে, বড় ট্রান্সফার ব্যর্থ?',
              'PMTUD',
              '1472 DF ব্যর্থ ও 1200 DF সফল হলে VPN/MTU বা path blackhole দেখুন।',
            ],
            [
              'নাম ব্যর্থ কিন্তু IP উত্তর দেয়?',
              'NSLookup',
              'DNS, search suffix ও resolver দেখুন; তারপর IP দিয়ে টেস্ট করুন।',
            ],
            ['রুট বদলেছে কি?', 'MTR দুবার', 'path hash, প্রথম ভিন্ন হপ ও RTT পরিবর্তন তুলনা করুন।'],
          ],
        },
      },
      {
        kind: 'heading',
        text: 'টুল ব্যবহারের উদাহরণ',
      },
      {
        kind: 'bullets',
        items: [
          'মাঝে মাঝে লস: Ping-এ ২০ প্যাকেট দিন। ২-৫% লস থাকলে Pathping/MTR চালান। মাঝের একটি হপে লস কিন্তু পরের হপ পরিষ্কার হলে "apparent control-plane rate limit" লিখুন, ভুয়া আউটেজ escalate করবেন না।',
          'ICMP ব্লক: Ping timeout কিন্তু TCP timing 443 সফল। টার্গেট সার্ভিস-রিচেবল; প্রমাণ হলো ICMP policy, হোস্ট মৃত নয়।',
          'MTU blackhole: PMTUD-এ 1472 DF timeout, 1200 DF সফল এবং non-DF সফল। বড় প্যাকেট ড্রপ হচ্ছে ও ICMP error চাপা পড়ছে; tunnel MTU কমান বা PMTUD ঠিক করুন।',
          'DNS না নেটওয়ার্ক: NSLookup কোনো ঠিকানা দেয় না কিন্তু IP ping হয়। সমস্যা name resolution, routing নয়।',
          'ওয়েব সার্ভিস ডাউন: Ping সফল কিন্তু TCP timing refused। হোস্ট ও পথ ঠিক, ওই পোর্টের listener বা firewall policy সমস্যা।',
          'রুট পরিবর্তন: MTR path hash আলাদা এবং প্রথম পরিবর্তিত হপটি টার্গেটের upstream। দুই রান ও সময় ইনসিডেন্টে সংযুক্ত করুন।',
        ],
      },
      {
        kind: 'heading',
        text: 'টুলের সীমা ও নিরাপদ ব্যবহার',
      },
      {
        kind: 'bullets',
        items: [
          'Ping সর্বোচ্চ ২০টি request। Traceroute/Pathping সর্বোচ্চ ৩০ হপ; Pathping প্রতি হপে ৪টি প্রোব।',
          'টুল সার্ভিসে একসাথে ৪টি রান চলে। ইন্টারঅ্যাকটিভ path diagnostics-এর আলাদা queue ও deadline আছে; ব্যস্ত queue-readable 429 দেয়, hang করে না।',
          'ICMP টুলের জন্য worker-কে ICMP পাঠানো/গ্রহণ করার অনুমতি দিতে হবে। অনুমতি না থাকলে UI error দেখায়; এটি টার্গেট ব্যর্থতা নয়।',
          'PMTUD সীমিত DF প্রোব বাজেটে চলে; এই ভার্সনে IPv6 PMTUD চালু নেই।',
          'টুলকে port scanner হিসেবে ব্যবহার করবেন না। TCP timing শুধু মনিটর করা টার্গেটের জানা সার্ভিস পোর্টের জন্য; যত কম প্রোবেই উত্তর মেলে ততটুকুই ব্যবহার করুন।',
          'টিকেটে টার্গেট, সময়, result summary ও path hash লিখুন। শুধু স্ক্রিনশটে সঠিক status ও timestamp হারিয়ে যায়।',
        ],
      },
      {
        kind: 'heading',
        text: 'কাজ ৫: ইনসিডেন্ট অ্যাকনলেজ',
      },
      {
        kind: 'image',
        src: '/docs/screen-alerts.png',
        alt: 'অ্যালার্ট পেজ',
        caption: 'ডিডুপ্লিকেট ইনসিডেন্ট ও Acknowledge বাটনসহ Alerts পেজ।',
      },
      {
        kind: 'bullets',
        items: [
          'Alerts খুলে Firing ফিল্টার করুন।',
          'Rule, target, severity, opened time, peak value ও suppression দেখুন।',
          'দায়িত্ব নিলে Acknowledge নির্বাচন করুন। এটি স্বয়ংক্রিয় escalation থামায়।',
          'Tools থেকে পাথ ট্রেস চালিয়ে টিকেটে incident ID ও path hash লিখুন।',
          'Clear window শেষে ইনসিডেন্ট স্বয়ংক্রিয়ভাবে resolve হয়; recovery summary সংরক্ষিত থাকে।',
        ],
      },
      {
        kind: 'heading',
        text: 'কাজ ৬: রক্ষণাবেক্ষণ ও পুনরুদ্ধার',
      },
      {
        kind: 'bullets',
        items: [
          'সার্কিট পরিবর্তনের আগে maintenance window দিন; suppressed incident খোলে কিন্তু page করে না।',
          'পরিবর্তনের পর PulseMonitorDatabase ও PulseMonitor সার্ভিস Running কি না দেখুন।',
          '/healthz ও Live indicator দেখুন, তারপর প্রথম সুস্থ স্যাম্পল নিশ্চিত করুন।',
          'ইনসিডেন্ট হাতে বন্ধ করবেন না; clear criteria-ই এটি resolve করবে।',
        ],
      },
    ],
  },
  {
    id: 'operations',
    title: '৬. টেকনিক্যাল আর্কিটেকচার, কনফিগারেশন ও অপারেশন',
    blocks: [
      { kind: 'heading', text: 'মূল অংশ' },
      {
        kind: 'bullets',
        items: [
          'React single-page application, স্থানীয় API প্রসেস পরিবেশন করে; লাইভ WebSocket দিয়ে স্ট্যাটাস ও টুল আউটপুট আসে।',
          'FastAPI: authentication, host/target CRUD, import, history, alerts, tools ও diagnostics।',
          'Windows monitor engine: নির্ধারিত ICMP/TCP/UDP প্রোব, ingestion, rollup ও alert evaluation।',
          'PostgreSQL 17: স্থানীয় ডেটাবেস, PulseMonitorDatabase সার্ভিস পরিচালিত।',
          'WinSW: PulseMonitor (web/API/engine) ও PulseMonitorDatabase।',
        ],
      },
      { kind: 'heading', text: 'ডেটা ও রিটেনশন' },
      {
        kind: 'bullets',
        items: [
          'Raw probe sample ও ১ মিনিটের rollup লাইভ ড্যাশবোর্ড ও ইনসিডেন্ট প্রমাণে ব্যবহৃত হয়।',
          '১ ঘণ্টার rollup দীর্ঘ ইতিহাসের জন্য রাখা হয়; trace run ও notification outbox-এর আলাদা রিটেনশন আছে।',
          'Maintenance ভবিষ্যতের partition তৈরি ও পুরনো row মুছে; শান্ত সময়ে এটি নির্ধারিত করুন।',
          'pg_dump দিয়ে PostgreSQL ব্যাকআপ নিন এবং হোস্টের বাইরে অন্তত একটি কপি রাখুন।',
        ],
      },
      { kind: 'heading', text: 'সার্ভিস ও হেলথ' },
      {
        kind: 'bullets',
        items: [
          'Services: PulseMonitor ও PulseMonitorDatabase, দুটোই Automatic ও Running।',
          'Health: http://localhost:59698/healthz - ready, database ও engine দেখায়।',
          'অ্যাপ্লিকেশন লগ PulseMonitor data ফোল্ডারে; service start ব্যর্থতা Windows Event Viewer-এ থাকে।',
          'UI খুলছে কিন্তু মান থেমে গেলে Live indicator ও PulseMonitor সার্ভিস দেখুন; PostgreSQL restart করার আগে কারণ জানুন।',
        ],
      },
      {
        kind: 'heading',
        text: 'নিরাপত্তা ও পরিবর্তন নিয়ন্ত্রণ',
      },
      {
        kind: 'bullets',
        items: [
          'ইনস্টলেশনের পরপর Settings থেকে প্রাথমিক অ্যাডমিন পাসওয়ার্ড বদলান।',
          'ওয়েব পোর্ট বিশ্বস্ত ম্যানেজমেন্ট নেটওয়ার্কে রাখুন; সরাসরি ইন্টারনেটে খুলবেন না।',
          'প্রতিটি আপগ্রেডের ভার্সন, SHA-256, ইনস্টলার উৎস ও অনুমোদনকারী লিখে রাখুন।',
          'আপগ্রেডের আগে ডেটাবেস ব্যাকআপ নিন; পরে লগইন ও health endpoint যাচাই করুন।',
        ],
      },
      { kind: 'heading', text: 'ইনসিডেন্ট লাইফসাইকল' },
      {
        kind: 'paragraph',
        text: 'একটি নির্দিষ্ট rule/target/worker key-এর জন্য একটিই খোলা ইনসিডেন্ট থাকে। নতুন মূল্যায়ন একই ইনসিডেন্ট হালনাগাদ করে; downstream ইনসিডেন্ট upstream parent-এর সাথে লিংক হয়ে suppress হতে পারে। Acknowledge করলে escalation থামে। Notification outbox-এ target, vantage, trigger value, link ও quick action সংরক্ষিত হয়। বাহ্যিক delivery adapter পরবর্তী ধাপ।',
      },
    ],
  },
  {
    id: 'troubleshooting',
    title: '৭. সাধারণ সমস্যা ও সমাধান (FAQ)',
    blocks: [
      {
        kind: 'table',
        table: {
          headers: ['সমস্যা', 'সম্ভাব্য কারণ', 'সমাধান'],
          rows: [
            [
              'পাসওয়ার্ড ভুল দেখাচ্ছে',
              'পুরনো পাসওয়ার্ড নোট বা পাসওয়ার্ড বদলানো হয়েছে',
              'বর্তমান অ্যাডমিন পাসওয়ার্ড ব্যবহার করুন; না জানলে elevated shell-এ PulseMonitor.exe --set-admin-password --password-file দিয়ে রিসেট করুন।',
            ],
            [
              'UI খুলছে কিন্তু মান পুরনো',
              'WebSocket বিচ্ছিন্ন বা ইঞ্জিন বন্ধ',
              'Live indicator ও Services দেখুন; PulseMonitor Running থাকতে হবে। /healthz খুলুন।',
            ],
            [
              'healthz-এ database false',
              'PostgreSQL বন্ধ বা ডিস্ক পূর্ণ',
              'PulseMonitorDatabase ও খালি ডিস্ক দেখুন; ডেটাবেস সার্ভিস তারপর PulseMonitor restart করুন।',
            ],
            [
              'Traceroute-এ শুধু তারা (star)',
              'পথে ICMP Time Exceeded ফিল্টার',
              'Path diagnostics-এর TCP timing/fallback ব্যবহার করুন; সেবা দিয়ে হোস্ট সত্যিই পাওয়া যায় কি না দেখুন।',
            ],
            [
              'CSV-তে Field required',
              'পুরনো ক্লায়েন্ট বা ফাইল নির্বাচন হয়নি',
              '১.৫.x-এ আপগ্রেড করুন; আবার ফাইল নির্বাচন করে multipart request নিশ্চিত করুন।',
            ],
            [
              'Path diagnostics-এ target তালিকা খালি',
              'v2 target backfill হয়নি',
              'Maintenance window-এ v2 backfill চালান বা Targets-এ target তৈরি করুন।',
            ],
            [
              'PMTUD সব timeout',
              'ICMP ফিল্টার বা MTU blackhole',
              'ছোট DF ও non-DF প্রোব তুলনা করুন; ছোট non-DF কাজ করলে ICMP error ফিল্টার হচ্ছে।',
            ],
            [
              'ইনস্টলার শুরু হচ্ছে না',
              'অ্যাডমিন অনুমোদন নেই',
              'Run as administrator নির্বাচন করুন ও UAC অনুমোদন করুন।',
            ],
          ],
        },
      },
      { kind: 'heading', text: 'সাধারণ প্রশ্ন' },
      {
        kind: 'bullets',
        items: [
          'ইন্টারনেট লাগবে কি? মনিটরিংয়ের জন্য না; অ্যাপ স্ব-হোস্টেড। রিলিজ ডাউনলোড বা ঐচ্ছিক ASN enrichment-এ ইন্টারনেট লাগে।',
          'ICMP ব্লক করা হোস্ট মনিটর করা যায়? হ্যাঁ, খোলা TCP পোর্টে TCP target দিন বা Path diagnostics-এ TCP timing ব্যবহার করুন।',
          'ব্যাকআপ কোথায়? RELEASING.md-এ বর্ণিত backup command ব্যবহার করুন এবং ডাম্প হোস্টের বাইরে রাখুন।',
          'পাবলিক পেজ ইন্টারনেটে দেওয়া যায়? এটি read-only কিন্তু হোস্টের নাম দেখায়; বিশ্বস্ত নেটওয়ার্ক বা authenticating reverse proxy-এর পেছনে রাখুন।',
        ],
      },
    ],
  },
  {
    id: 'support',
    title: '৮. সাপোর্ট ও যোগাযোগের তথ্য',
    blocks: [
      { kind: 'heading', text: 'যোগাযোগের মাধ্যম' },
      {
        kind: 'bullets',
        items: [
          'প্রজেক্ট ইস্যু: https://github.com/intrex-digital/ping-monitor/issues',
          'রিলিজ ডাউনলোড: https://github.com/intrex-digital/ping-monitor/releases',
          'স্থানীয় অ্যাডমিন: যাঁর অ্যাডমিন ইউজারনেম ও পাসওয়ার্ড আছে।',
          'সময়সূচি: আপনার প্রতিষ্ঠানের নেটওয়ার্ক অপারেশন রোটা অনুসরণ করুন; টুল ২৪/৭ চলে।',
        ],
      },
      { kind: 'heading', text: 'জরুরি সমস্যার ধাপ' },
      {
        kind: 'table',
        table: {
          headers: ['ধাপ', 'পরিধি', 'প্রতিক্রিয়ার লক্ষ্য'],
          rows: [
            [
              'ধাপ ১ - সার্ভিস ডেস্ক',
              'লগইন, ব্যবহার, পাসওয়ার্ড রিসেট, প্রাথমিক হোস্ট চেক',
              '৪ কর্মঘণ্টার মধ্যে',
            ],
            [
              'ধাপ ২ - নেটওয়ার্ক/সিস্টেম',
              'একটানা প্রোব ব্যর্থতা, সার্ভিস/ডেটাবেস ত্রুটি, পাথ প্রমাণ',
              '৮ কর্মঘণ্টার মধ্যে',
            ],
            ['ধাপ ৩ - ইঞ্জিনিয়ারিং', 'সম্পূর্ণ আউটেজ, ডেটা নষ্ট, নিরাপত্তা ঘটনা', '১ ঘণ্টার মধ্যে'],
          ],
        },
      },
      {
        kind: 'note',
        text: 'ইস্যু খোলার সময় ভার্সন, /healthz output, সার্ভিসের অবস্থা, আক্রান্ত টার্গেট, স্ক্রিনশট এবং সর্বশেষ trace/job ID দিন। অ্যাডমিন পাসওয়ার্ড বা ডেটাবেস credential কখনো শেয়ার করবেন না।',
      },
    ],
  },
]
