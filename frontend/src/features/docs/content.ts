/** Bilingual documentation content for the current PulseMonitor release. */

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

export const DOC_VERSION = '2.0.21'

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
            ['Release date', '31 December 2026'],
            ['Document status', 'Current for this release'],
            ['Source of truth', 'Release notes and the installed application'],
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
        text: 'Only the public status page and sign-in screen are unauthenticated. The console and every management page require a signed-in session. The public page is read-only, but it can reveal configured site, group, target names and status; publish it only where that information is appropriate.',
      },
    ],
  },
  {
    id: 'requirements',
    title: '2. System Requirements & Prerequisites',
    blocks: [
      { kind: 'heading', text: 'Operating system and browser' },
      {
        kind: 'table',
        table: {
          headers: ['Item', 'Requirement'],
          rows: [
            [
              'Operating system',
              '64-bit Windows 10 or later (the installer requires Windows 10.0 or later).',
            ],
            [
              'Browser',
              'A current version of Microsoft Edge, Google Chrome or Mozilla Firefox with JavaScript enabled.',
            ],
            [
              'Screen',
              'The interface is responsive; a larger display is more convenient for wide tables and diagrams.',
            ],
            [
              'Disk space',
              'Allow room for the installer, PostgreSQL and database growth. Usage depends on target count, probe frequency and retained history; monitor free disk space.',
            ],
          ],
        },
      },
      { kind: 'heading', text: 'Software and network' },
      {
        kind: 'bullets',
        items: [
          'Microsoft Edge, Google Chrome or Mozilla Firefox, current version.',
          'Administrator rights to install or upgrade the Windows services. The installer bundles PostgreSQL and the required runtime; a separate PostgreSQL installation is not required.',
          'The HTTPS web listener defaults to TCP 59698. The installer lets you choose its listen address and port; permit only the client networks that should reach it.',
          'The PulseMonitor host needs the outbound probe traffic required by your targets. ICMP-based traces also depend on routers returning ICMP Time Exceeded, which some networks filter or rate-limit.',
          'External DNS/HTTP lookups are optional and disabled by default. Enable only the lookup capabilities you need, and allow the corresponding outbound traffic.',
        ],
      },
      { kind: 'heading', text: 'Accounts and permissions' },
      {
        kind: 'bullets',
        items: [
          'An administrator account created during setup, or an existing account on an upgraded installation.',
          'Access to Windows Services or an elevated PowerShell window for service recovery.',
          'A protected backup destination with enough capacity for the database and its retention period.',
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
          'Download PulseMonitor-Setup.exe from the official GitHub Releases page. Verify the release checksum when one is published.',
          'Run the installer as an administrator and approve the Windows UAC prompt.',
          'Choose a listen address and web port. The default port is 59698; use a specific local/LAN address when appropriate, and avoid exposing the service directly to the public Internet.',
          'On a new installation, create the initial administrator account. On an upgrade, follow the installer prompts and keep the existing application data.',
          'The installer installs the application and bundled PostgreSQL, applies the database schema, registers the PulseMonitor and PulseMonitorDatabase Windows services, and configures the selected listener/firewall rule.',
          'Open https://localhost:59698/ for the default local installation, or use the HTTPS address and port selected in setup. The default certificate is self-signed, so a browser may show a trust warning; verify that you are connecting to the intended PulseMonitor host before proceeding. Sign in with an administrator account; a user with 2FA enabled must also enter the current authenticator code.',
        ],
      },
      { kind: 'heading', text: 'Verify the installation' },
      {
        kind: 'bullets',
        items: [
          'Open the application URL and sign in. Confirm the top-bar monitoring state and live connection indicator are healthy.',
          'On the PulseMonitor host, open the loopback-only /healthz endpoint on the configured listener port (default: https://127.0.0.1:59698/healthz). It should return status ready, database true and engine true.',
          'In Windows Services, confirm PulseMonitor and PulseMonitorDatabase are running. If either is stopped, inspect its service log and Windows Event Viewer before restarting it.',
          'Check the installed version in the application/release information and compare it with the installer release.',
        ],
      },
      {
        kind: 'note',
        text: 'The installer takes a database backup before replacing files during an upgrade. Keep an independent backup as well. Never delete the PostgreSQL data directory to solve a login or startup problem.',
      },
    ],
  },
  {
    id: 'ui',
    title: '4. User Interface & Feature Guide',
    blocks: [
      {
        kind: 'image',
        src: '/docs/screen-public.png',
        alt: 'PulseMonitor public status page with site and target status',
        caption:
          'Public status is read-only and refreshes automatically. The screenshot uses synthetic documentation data.',
      },
      {
        kind: 'table',
        table: {
          headers: ['Navigation group', 'Page', 'Purpose and main actions'],
          rows: [
            [
              'Overview',
              'Public status',
              'Unauthenticated, read-only status view. Choose a configured site and view its groups and targets; status refreshes every five seconds. Public visibility can be disabled in Hardening.',
            ],
            [
              'Overview',
              'Console',
              'Live legacy host-monitor dashboard. Search hosts, add/edit/delete a host, import a host list, inspect current state/latency/loss, open host details and reset statistics. A Console device is not added to Targets automatically.',
            ],
            [
              'Monitor',
              'Targets',
              'Manage the separate target inventory: protocol and port, probe interval/timeout, site, tags, DSCP/DF, optional DNS checks, enablement and alert profile. To promote a Console device, explicitly choose it from the Add target picker.',
            ],
            [
              'Monitor',
              'Groups & sites',
              'Create and edit hierarchical sites and device groups, set parent relationships/descriptions, assign targets to groups and attach groups to sites. Use the page switcher for the separate Site view.',
            ],
            [
              'Monitor',
              'Site view',
              'Choose a site and display its target health in a diagram or expandable tree. This is a read view; change sites, groups and membership in Groups & sites.',
            ],
            [
              'Monitor',
              'Alerts',
              'Incidents tab filters firing/resolved state and severity, shows duration/evidence/suppression, and lets an operator acknowledge an active incident. Manage alerts contains rule, maintenance-window, dependency and monitor-health controls.',
            ],
            [
              'Monitor',
              'Logs',
              'Outage history for Console hosts, not general application logs. Filter by host and open/closed state, then compare down/up timestamps and duration.',
            ],
            [
              'Monitor',
              'Reports',
              'Build an availability/SLA report for all targets, a group, a site or a target over a chosen time range; export the report and create/manage scheduled delivery.',
            ],
            [
              'Monitor',
              'Observability',
              'Configure SNMP v2c/v3 polling profiles and inspect SNMP traps and syslog events. Pattern rules can turn matching events into incidents; select a target to inspect samples.',
            ],
            [
              'Manage',
              'IP Address Management',
              'Track managed IPv4/IPv6 prefixes, generated address records, ISP/customer assignments, upstream provenance, bulk imports, subnet operations, utilization, lease alerts, IANA references and change history.',
            ],
            [
              'Manage',
              'Configuration',
              'Save SSH device credentials with a verified host key, run configuration backups, inspect snapshots/diffs, and enroll/revoke authenticated Windows or Linux server agents.',
            ],
            [
              'Manage',
              'Topology',
              'Enroll/revoke remote probe workers, assign targets, model target dependencies, calculate an affected subtree, and arrange live topology nodes.',
            ],
            [
              'Manage',
              'Automation',
              'Create, rotate and revoke scoped API tokens. Tokens can grant read, target-write, alert-write, metrics-read or export access; the secret is shown only when created/rotated.',
            ],
            [
              'System',
              'Users',
              'Create, edit, disable and delete users; assign admin/operator/viewer roles and optional site scopes; enroll/disable TOTP; optionally configure LDAP/Active Directory authentication.',
            ],
            [
              'System',
              'Hardening',
              'Control public status and firewall policy, scheduled encrypted database backups, backup retention and log rotation; create backups and restore a verified backup.',
            ],
            [
              'System',
              'Settings',
              'Tune legacy monitoring cadence and warning thresholds, configure external lookup/resolver policies, control the monitor service, change the signed-in user password and check/apply available releases.',
            ],
            [
              'Tools & help',
              'Network utilities',
              'Run subnet calculations, reservation import/export, bounded ICMP/TCP discovery, Wake-on-LAN and mail-health checks. Use IP Address Management for the full managed-prefix inventory.',
            ],
            [
              'Tools & help',
              'Tools',
              'Run the 15 on-demand diagnostic and lookup tools, pivot from one result to another, inspect job results, and copy/export results where available.',
            ],
            [
              'Tools & help',
              'Docs',
              'Use this English/Bangla guide, switch language, navigate its eight chapters and print or save the current manual as PDF.',
            ],
            [
              'Top bar',
              'Shared controls',
              'Grouped navigation, theme selection, monitoring service state, live-channel state and sign-out. Non-admin users do not see the Users destination.',
            ],
          ],
        },
      },
      {
        kind: 'image',
        src: '/docs/screen-console.png',
        alt: 'PulseMonitor Console monitoring dashboard',
        caption:
          'Console overview with synthetic documentation data. Console hosts remain separate from Targets until an operator explicitly adds them.',
      },
      {
        kind: 'image',
        src: '/docs/screen-targets.png',
        alt: 'PulseMonitor Targets page',
        caption:
          'Targets inventory with synthetic examples; target membership and probe settings are managed explicitly.',
      },
      {
        kind: 'image',
        src: '/docs/screen-inventory.png',
        alt: 'Groups and sites management page',
        caption:
          'Synthetic documentation data shows site/group hierarchy and target membership; use the switcher to open Site view.',
      },
      {
        kind: 'image',
        src: '/docs/screen-site-view.png',
        alt: 'Site view showing grouped target health',
        caption:
          'Site view visualizes a selected site and its groups in a diagram or tree; sample names and addresses are synthetic.',
      },
      { kind: 'heading', text: 'Reading the status colours' },
      {
        kind: 'bullets',
        items: [
          'Up: the latest monitoring evaluation is healthy.',
          'Degraded: a target is responding but has crossed a configured warning condition.',
          'Down: the target failed the configured health criteria; confirm with the incident and a follow-up diagnostic.',
          'Unknown: no usable recent evaluation is available. Check whether the target is enabled, the monitor is running and a first probe has completed.',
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
        text: 'Open Manage → IP Address Management. Use Managed prefixes for address space your organization manages. The workspace also provides an address table, ISP manager, IANA reference, lease monitoring and change history. ISP manager contains customer records, source provenance, assignments, import, prefix operations and reports. IANA data is a reference, not a record of your allocations.',
      },
      {
        kind: 'bullets',
        items: [
          'Register prefixes with CIDR, VRF, source/reference, dates and optional site/VLAN. Record upstream/provider provenance and return obligations in ISP manager → Source blocks.',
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
        caption:
          'Targets page with synthetic examples. Console devices are added only when selected by an operator.',
      },
      {
        kind: 'bullets',
        items: [
          'In Console, choose Add host and enter the host details. This creates a Console device only; it does not add a Target.',
          'To monitor it through Targets, open Targets → Add target and select it from "Pick from Console device list (optional)", or enter the target manually. Selecting a Console device is the explicit promotion step.',
          'Choose ICMP, TCP connect or UDP. TCP/UDP targets need a port. Enter the probe interval, timeout and payload appropriate for the link and monitoring objective.',
          'Set the target site/subnet/tags if useful. Select Default, Clean/low jitter or Noisy WAN/wireless alert profile; edit JSON overrides only when you understand the rule changes.',
          'Review optional DNS timing, DF flag and DSCP settings. Save, then check the target state after probes have run.',
        ],
      },
      { kind: 'heading', text: 'Workflow 3: import hosts from CSV' },
      {
        kind: 'bullets',
        items: [
          'Open Console and choose Import. Follow the importer’s displayed format/column guidance rather than reusing an old spreadsheet layout.',
          'Select the file and inspect the preview. Check row errors and duplicates before confirming the import.',
          'Import only data you intend to monitor, then verify the resulting Console devices.',
        ],
      },
      { kind: 'heading', text: 'Workflow 4: run a network tool' },
      {
        kind: 'image',
        src: '/docs/screen-tools.png',
        alt: 'Network tools page',
        caption:
          'The grouped Tools workspace with external lookups disabled; inputs and displayed targets are synthetic or blank.',
      },
      {
        kind: 'bullets',
        items: [
          'Open Tools and choose a category from the sidebar switcher (Connectivity, DNS & Mail, Address & Routing, Time & Security).',
          'Enter a hostname, IP, target or other input shown by the selected tool, then run the check and inspect its status and timestamp.',
          'Where available, use result actions to copy JSON, export CSV, clear a run or pivot into a related IP/Ping/DNS/BGP check.',
          'External lookup tools are disabled by default. Settings → Lookup tools has a master outbound switch plus RDAP and remote-port-scan controls; queried destinations may be sent to external resolvers or registries when enabled.',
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
        caption: 'Synthetic incidents demonstrate the alert filters, state and Acknowledge action.',
      },
      {
        kind: 'bullets',
        items: [
          'Open Alerts → Incidents and filter by Firing/Resolved and Critical/Warning.',
          'Read the rule, target, severity, opened time, duration, sample count, peak value and suppression state.',
          'Choose Acknowledge when you take ownership. Acknowledging stops further automatic escalation for that incident.',
          'Run an appropriate tool from Tools, then record the incident ID, timestamp and result/path hash in your own ticket.',
          'The alert rule’s clear window controls when a firing incident resolves; the resolved row remains available for review.',
        ],
      },
      { kind: 'heading', text: 'Workflow 6: maintenance and recovery' },
      {
        kind: 'bullets',
        items: [
          'In Alerts → Manage alerts, create a maintenance window scoped to a target or site, with the correct start and end time. Check the incident suppression indicator during the window.',
          'After planned work, confirm PulseMonitorDatabase and PulseMonitor services are running on the server.',
          'From the server itself, check the loopback-only /healthz endpoint; in the app, confirm the live connection and new healthy samples.',
          'Leave incident history intact; the alert clear criteria resolve a firing incident.',
        ],
      },
      { kind: 'heading', text: 'Workflow 7: organize sites and groups' },
      {
        kind: 'image',
        src: '/docs/screen-inventory.png',
        alt: 'Groups and sites management workspace',
        caption: 'Synthetic example of the dedicated management page and its switcher.',
      },
      {
        kind: 'bullets',
        items: [
          'Open Monitor → Groups & sites. Create a site, then create one or more device groups; choose parent entries to build a hierarchy.',
          'Use each group’s Manage action to assign targets. Use a site’s Manage action to attach groups. Edit descriptions and parent relationships as your inventory changes.',
          'Use the page switcher to open Site view, select the site, and choose Diagram or Tree. The view summarizes up/degraded/down/unknown and paused targets; it does not edit membership.',
          'For the unauthenticated Public status page, configure only the sites/groups/targets that are appropriate to expose and verify the page while signed out.',
        ],
      },
      { kind: 'heading', text: 'Workflow 8: create and export an SLA report' },
      {
        kind: 'image',
        src: '/docs/screen-reports.png',
        alt: 'SLA report builder and scheduled delivery',
        caption:
          'Synthetic scheduled report with scope, date range, SLA target and delivery controls.',
      },
      {
        kind: 'bullets',
        items: [
          'Open Monitor → Reports. Choose all targets, a device group, site or individual target.',
          'Set the start/end times and SLA target. The end must be after the start; generate the report to inspect availability, excluded maintenance, downtime and incidents.',
          'Use CSV, PDF or Excel to export the same query. Check the selected scope and time zone before sharing.',
          'For recurring delivery, add a schedule name, daily/weekly/monthly cadence, report period, delivery time and one or more configured channels (email, chat or page). Review, disable or delete schedules from the list.',
        ],
      },
      { kind: 'heading', text: 'Workflow 9: collect SNMP and syslog evidence' },
      {
        kind: 'image',
        src: '/docs/screen-observability.png',
        alt: 'SNMP and observability configuration workspace',
        caption:
          'Synthetic SNMP profile, syslog/trap evidence and pattern-rule controls; no credentials are shown.',
      },
      {
        kind: 'bullets',
        items: [
          'Open Monitor → Observability and select a target. Save an SNMP v2c or v3 profile using the device’s approved credentials and compatible security settings.',
          'Inspect recent samples for CPU, memory and unknown OIDs. A profile can be deleted if the target or credentials change.',
          'Review recent syslog events and SNMP traps. Create a pattern rule only after testing that the expression matches the intended event; choose source and severity.',
          'Treat communities, usernames and authentication/privacy keys as credentials. Do not paste them into tickets, screenshots or source control.',
        ],
      },
      { kind: 'heading', text: 'Workflow 10: use Network utilities safely' },
      {
        kind: 'image',
        src: '/docs/screen-network-utilities.png',
        alt: 'Network utilities workspace',
        caption:
          'Synthetic reservation data and the subnet, discovery, Wake-on-LAN and mail-health utilities.',
      },
      {
        kind: 'bullets',
        items: [
          'For subnet calculations, enter a CIDR and choose Calculate. Use the reservation import/export controls for the legacy reservation list; use IP Address Management for governed prefix/address records.',
          'For discovery, enter an authorized CIDR, select ICMP or TCP (and a port for TCP), then run the bounded sweep. Review responsive addresses before using Add target; discovery does not automatically create targets.',
          'For Wake-on-LAN, confirm the MAC and authorized subnet before sending the magic packet. It requires a network path that can deliver the broadcast.',
          'For mail health, enter the domain and optionally a DKIM selector and source IP. Review SPF/DMARC, optional DKIM and blocklist evidence; a partial result is not a pass.',
        ],
      },
      { kind: 'heading', text: 'Workflow 11: configuration, topology and automation' },
      {
        kind: 'bullets',
        items: [
          'Configuration: select a target, supported vendor and SSH account, pin a verified SSH host key, save the profile and run a backup. Review snapshot status and the diff; revoke server agents when they are no longer trusted.',
          'Topology: enroll a remote probe with a region, staleness timeout and explicit target assignments; securely record its enrollment token. Add dependency edges, calculate an affected subtree and drag nodes to arrange the view.',
          'Automation: create a named API token with only the scopes it needs and an expiry when possible. Copy its secret at creation/rotation and store it in an approved secret manager; rotate or revoke it when exposed or unused.',
          'Use /api/metrics only when metrics are enabled and a token has metrics:read; use export endpoints only with the export scope.',
        ],
      },
      { kind: 'heading', text: 'Workflow 12: users, hardening and settings' },
      {
        kind: 'image',
        src: '/docs/screen-system.png',
        alt: 'PulseMonitor system administration page',
        caption: 'Settings page with synthetic configuration values; secrets are left blank.',
      },
      {
        kind: 'bullets',
        items: [
          'Users: create named accounts, choose the least-privileged role and optional site scope, then require each user to enroll TOTP when appropriate. Test a directory-authentication change with a controlled account before relying on it.',
          'Hardening: decide whether public status should be enabled, set backup and log-rotation policy, create a backup and confirm it is verified. Restore only after confirming the selected backup and recovery plan.',
          'Settings: use a timing preset as a starting point or tune intervals, retries, timeout, failure threshold and warning thresholds. Save to apply changes; estimate the detection delay before increasing probe frequency.',
          'Lookup tools: keep the master switch off unless required. Enable RDAP or public port scanning only when there is an approved use case; external queries disclose the queried data to the destination service.',
          'After changing a password, sign in again with the new password. Check updates and follow the release instructions; do not interrupt an active database migration.',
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
          'The React web interface is served by the local FastAPI application. Signed-in pages use the API and a live WebSocket channel for monitoring updates.',
          'The FastAPI application provides authentication, Console hosts, Targets, imports, incident/history APIs, network tools and administration features.',
          'The PulseMonitor Windows service runs the API and monitoring processes; PulseMonitorDatabase runs the bundled local PostgreSQL database.',
          'The installer registers the services and stores database connection configuration protected with Windows DPAPI. PostgreSQL is not intended to be exposed as a client-facing service.',
          'Console hosts and Targets are distinct inventories/workflows. A Console host appears as a Target only after an operator explicitly adds/promotes it.',
        ],
      },
      { kind: 'heading', text: 'Request and monitoring flow' },
      {
        kind: 'bullets',
        items: [
          'The monitor schedules probes for enabled hosts/targets and records results in PostgreSQL. The live channel updates signed-in pages; Public status polls a read-only endpoint every five seconds.',
          'Alert rules evaluate configured metrics and time windows. Incidents can be acknowledged, resolved after their clear criteria, or marked as suppressed by maintenance/dependency policy.',
          'Reports summarize target availability for a selected scope and time window; maintenance periods are excluded from the calculation.',
          'Data volume depends on the number of monitored objects, probe intervals and configured retention. Monitor database/free-disk use and review the installed retention status rather than assuming a fixed retention period.',
        ],
      },
      { kind: 'heading', text: 'Web transport, authentication and permissions' },
      {
        kind: 'bullets',
        items: [
          'PulseMonitor serves HTTPS by default. The default certificate is self-signed; a browser trust warning is expected until an administrator installs/trusts an appropriate certificate. A deployment can supply its own PEM certificate and key through PINGMONITOR_SSL_CERTFILE and PINGMONITOR_SSL_KEYFILE.',
          'The installer defaults to TCP 59698 and lets an administrator select the listener address and port. Firewall access should be limited to approved client networks; do not expose the unauthenticated public page or admin console directly to the Internet.',
          'The root Public status page and Login are unauthenticated. Console and management routes require a session. Roles are admin, operator and viewer; administrators can scope users to sites, enroll TOTP, or configure optional LDAP/Active Directory.',
          'The /healthz operational endpoint is loopback-only and reports database and active engine readiness. Run it from the PulseMonitor host; a remote 404 is intentional. The signed-in /api/health endpoint only confirms that the API responds.',
          'Application logs and service failures are diagnosed from the installation’s service/data logs and Windows Event Viewer. The in-app Logs page is host outage history, not the process log viewer.',
        ],
      },
      { kind: 'heading', text: 'Monitoring and lookup configuration' },
      {
        kind: 'bullets',
        items: [
          'Settings provides Fast, Balanced and Low-noise presets plus probe interval, retry, timeout, failure threshold and warning latency/loss values. Saved settings take effect immediately; check the estimated time-to-Down before making probes more frequent.',
          'Outbound lookups are disabled by default. The external-lookup master switch, RDAP/Whois switch and remote-port-scan switch are separate controls. Enabling a lookup can disclose the queried hostname/IP to the configured resolver or third-party service.',
          'DNS primary/secondary resolvers and the default SNTP server are configurable. IPinfo token storage is handled by the app’s protected credential mechanism; do not paste tokens into screenshots or issue reports.',
          'The monitoring-service control pauses/resumes background monitoring without stopping the web dashboard or lookup tools.',
        ],
      },
      { kind: 'heading', text: 'Backups, upgrades and recovery' },
      {
        kind: 'bullets',
        items: [
          'Hardening can enable scheduled encrypted database backups, choose the interval and retention count, set log rotation limits, create a backup on demand and restore a verified backup. Scheduled backups are disabled by default.',
          'An upgrade installer takes a database backup before replacing application files. Keep a separate protected/off-host copy and periodically verify that a recovery path works.',
          'Before an upgrade, record the installed version and release source, review the release notes and arrange a maintenance window. Afterward, verify sign-in, service state, /healthz and recent monitoring samples.',
          'Treat restore as a database-wide recovery action: confirm the selected backup, expected data-loss point and operator approval before proceeding.',
        ],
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
              'Browser shows a certificate warning',
              'The default HTTPS certificate is self-signed or the certificate name does not match the address.',
              'Verify the address and certificate with the administrator. Install/trust the approved certificate; do not bypass an unexpected certificate or host-name mismatch.',
            ],
            [
              'Cannot open the dashboard',
              'Wrong scheme/address/port, listener binding, firewall, or stopped service.',
              'Use https:// with the configured address and port. From the server, check PulseMonitor service state and the loopback /healthz endpoint; confirm the client network is allowed by the firewall.',
            ],
            [
              'Remote /healthz returns 404',
              'The operational health probe is restricted to loopback.',
              'Run /healthz on the PulseMonitor host. A remote 404 is intentional; use the authenticated UI/API for remote checks.',
            ],
            [
              'The page loads but shows Offline or stale status',
              'The live WebSocket is reconnecting or the monitoring process is stopped.',
              'Check the top-bar state, PulseMonitor service and local /healthz. Retry after the service is healthy; do not interpret old values as current.',
            ],
            [
              'A Console device is missing from Targets',
              'The inventories are intentionally separate; adding a Console host does not auto-promote it.',
              'Open Targets → Add target and explicitly choose the Console device, or enter the target manually. Review its protocol and probe settings before saving.',
            ],
            [
              'Could not load IP reservations / server answered 500',
              'The reservations API request failed; the UI error alone does not identify whether the cause is input, database or service state.',
              'Retry once and confirm the server is healthy locally. Check the selected CIDR and the PulseMonitor service/database logs for the matching timestamp. Do not delete or recreate the database; if it persists, report the sanitized error and request details.',
            ],
            [
              'External lookup says disabled or unavailable',
              'Lookup policy is off, a specific sub-option is disabled, or outbound DNS/HTTPS is blocked.',
              'In Settings → Lookup tools, check the master and relevant RDAP/remote-scan option. Verify resolver and outbound connectivity; a remote scan should run only for authorized targets.',
            ],
            [
              'Traceroute shows stars or PMTUD times out',
              'Routers or the destination filter/rate-limit ICMP, or the path has an MTU blackhole.',
              'Use TCP timing for a known service port, compare small/large DF and non-DF behavior where available, and treat a missing intermediate-hop reply as inconclusive if later hops respond.',
            ],
            [
              'A TOTP code is rejected',
              'The code expired, the authenticator account is wrong or the server/device clocks differ.',
              'Use the current code for the correct PulseMonitor account and check time synchronization. Ask an administrator to reset/re-enroll TOTP if needed.',
            ],
            [
              'SNMP samples are missing',
              'Target reachability, SNMP version/credentials, agent access policy or profile configuration is incorrect.',
              'Verify the target and device SNMP settings, use the matching v2c/v3 profile, check UDP 161 reachability from the server and inspect the displayed profile error.',
            ],
          ],
        },
      },
      { kind: 'heading', text: 'FAQ' },
      {
        kind: 'bullets',
        items: [
          'Does PulseMonitor need Internet access? Not for probes to reachable internal targets. Release checks, IANA synchronization and optional external lookup tools need outbound access.',
          'Can I monitor a host that blocks ICMP? Use a TCP target on a known open service port; TCP connect checks do not prove application-level health.',
          'Where are backups managed? Open System → Hardening to configure scheduled encrypted backups, create one, inspect verification/checksum and restore a verified copy. Keep a protected off-host copy.',
          'Can I expose the Public status page? It is unauthenticated and read-only, but reveals configured site/group/target names and health. Restrict network access and disable it when it is not needed.',
          'Why do lookup results show partial data? Each provider/family can fail independently; inspect the per-source status, resolver and error rather than treating partial output as a complete answer.',
          'Are Console devices automatically monitored as Targets? No. Add them explicitly from Targets → Add target.',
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
          'Project issue tracker: https://github.com/intrex-digital/ping-monitor/issues',
          'Official release downloads and notes: https://github.com/intrex-digital/ping-monitor/releases',
          'For installation credentials, network policy, backups and local service access, contact the administrator responsible for your PulseMonitor instance.',
          'No vendor response-time commitment, phone number or support SLA is defined in this manual. Follow your organization’s support and incident process.',
        ],
      },
      { kind: 'heading', text: 'What to include in a support request' },
      {
        kind: 'note',
        text: 'Include the PulseMonitor version, Windows version, steps to reproduce, local /healthz result (sanitize host details), service state, approximate timestamp/time zone, affected target/job/incident ID and a screenshot with sensitive data redacted. Never attach passwords, TOTP seeds, API tokens, IPinfo/LDAP/SSH/SNMP secrets, session cookies or unredacted private network diagrams.',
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
            ['প্রকাশের তারিখ', '৩১ ডিসেম্বর ২০২৬'],
            ['ডকুমেন্টের অবস্থা', 'এই রিলিজের জন্য হালনাগাদ'],
            ['তথ্যের নির্ভরযোগ্য উৎস', 'রিলিজ নোট ও ইনস্টল করা অ্যাপ্লিকেশন'],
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
        text: 'শুধু পাবলিক স্ট্যাটাস পেজ ও সাইন-ইন স্ক্রিনে লগইন লাগে না। কনসোল এবং সব ম্যানেজমেন্ট পেজে সাইন-ইন করতে হয়। পাবলিক পেজ read-only, তবে এতে কনফিগার করা site, group, target-এর নাম ও অবস্থা দেখা যেতে পারে; এই তথ্য যাদের জন্য উপযুক্ত, শুধু তাদের জন্য পেজটি প্রকাশ করুন।',
      },
    ],
  },
  {
    id: 'requirements',
    title: '২. সিস্টেম রিকোয়ারমেন্ট ও পূর্বশর্ত',
    blocks: [
      { kind: 'heading', text: 'অপারেটিং সিস্টেম ও ব্রাউজার' },
      {
        kind: 'table',
        table: {
          headers: ['বিষয়', 'প্রয়োজনীয়তা'],
          rows: [
            [
              'অপারেটিং সিস্টেম',
              '৬৪-বিট Windows 10 বা পরবর্তী সংস্করণ (ইনস্টলারে Windows 10.0 বা পরবর্তী সংস্করণ লাগে)।',
            ],
            [
              'ব্রাউজার',
              'JavaScript চালু থাকা Microsoft Edge, Google Chrome বা Mozilla Firefox-এর বর্তমান সংস্করণ।',
            ],
            ['স্ক্রিন', 'ইন্টারফেস responsive; বড় টেবিল ও diagram দেখার জন্য বড় স্ক্রিন সুবিধাজনক।'],
            [
              'ডিস্ক স্পেস',
              'ইনস্টলার, PostgreSQL ও ডেটাবেস বৃদ্ধির জন্য জায়গা রাখুন। Target সংখ্যা, probe interval এবং history retention অনুযায়ী ব্যবহার বদলায়; ফ্রি ডিস্ক পর্যবেক্ষণ করুন।',
            ],
          ],
        },
      },
      { kind: 'heading', text: 'সফটওয়্যার ও নেটওয়ার্ক' },
      {
        kind: 'bullets',
        items: [
          'Microsoft Edge, Google Chrome অথবা Mozilla Firefox-এর হালনাগাদ ভার্সন।',
          'Windows service ইনস্টল বা আপগ্রেড করতে Administrator অনুমতি। Installer-এ PostgreSQL ও প্রয়োজনীয় runtime আছে; আলাদা PostgreSQL ইনস্টল করতে হয় না।',
          'HTTPS web listener-এর default TCP পোর্ট 59698। Installer-এ listen address ও port বেছে নেওয়া যায়; প্রয়োজনীয় client network-গুলোতেই access দিন।',
          'PulseMonitor host থেকে target অনুযায়ী outbound probe traffic অনুমোদন করুন। ICMP trace-এর জন্য router-এর ICMP Time Exceeded reply লাগে; কিছু নেটওয়ার্ক এটি filter বা rate-limit করে।',
          'বাহ্যিক DNS/HTTP lookup ঐচ্ছিক এবং default-ভাবে বন্ধ। শুধু প্রয়োজনীয় lookup চালু করুন এবং সংশ্লিষ্ট outbound traffic অনুমোদন করুন।',
        ],
      },
      { kind: 'heading', text: 'অ্যাকাউন্ট ও অনুমতি' },
      {
        kind: 'bullets',
        items: [
          'Setup-এ তৈরি administrator account অথবা upgrade করা installation-এর বিদ্যমান account।',
          'Service recovery-এর জন্য Windows Services বা elevated PowerShell-এ প্রবেশাধিকার।',
          'Database ও retention period-এর জন্য যথেষ্ট capacity-সহ সুরক্ষিত backup destination।',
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
          'অফিশিয়াল GitHub Releases পেজ থেকে PulseMonitor-Setup.exe ডাউনলোড করুন। রিলিজে checksum থাকলে যাচাই করুন।',
          'Installer Administrator হিসেবে চালান এবং Windows UAC অনুমোদন করুন।',
          'Listen address ও web port বেছে নিন। Default port 59698; উপযুক্ত হলে নির্দিষ্ট local/LAN address ব্যবহার করুন এবং সরাসরি public Internet-এ service প্রকাশ করবেন না।',
          'নতুন ইনস্টলেশনে প্রাথমিক administrator account তৈরি করুন। Upgrade-এ installer-এর নির্দেশনা মেনে চলুন এবং বিদ্যমান application data রাখুন।',
          'Installer application ও bundled PostgreSQL ইনস্টল, database schema প্রয়োগ, PulseMonitor এবং PulseMonitorDatabase Windows service নিবন্ধন এবং নির্বাচিত listener/firewall rule কনফিগার করে।',
          'Default local installation-এর জন্য https://localhost:59698/ খুলুন, অথবা setup-এ নির্বাচিত HTTPS address ও port ব্যবহার করুন। Default certificate self-signed হওয়ায় browser trust warning দেখাতে পারে; এগোনোর আগে নিশ্চিত হোন যে সঠিক PulseMonitor host-এ সংযোগ করছেন। Administrator account দিয়ে sign in করুন; 2FA চালু থাকলে বর্তমান authenticator code-ও দিন।',
        ],
      },
      { kind: 'heading', text: 'ইনস্টলেশন যাচাই' },
      {
        kind: 'bullets',
        items: [
          'Application URL খুলে sign in করুন। Top bar-এর monitoring state এবং live connection indicator ঠিক আছে কি না দেখুন।',
          'PulseMonitor host থেকেই configured listener port-এ loopback-only /healthz খুলুন (default: https://127.0.0.1:59698/healthz)। এতে status ready, database true এবং engine true থাকা উচিত।',
          'Windows Services-এ PulseMonitor ও PulseMonitorDatabase চলছে কি না দেখুন। কোনোটি বন্ধ থাকলে restart করার আগে service log ও Windows Event Viewer পরীক্ষা করুন।',
          'Application/release information-এ installed version দেখে installer release-এর সঙ্গে মেলান।',
        ],
      },
      {
        kind: 'note',
        text: 'Upgrade-এর সময় file পরিবর্তনের আগে installer database backup নেয়। পাশাপাশি নিজস্ব backup রাখুন। Login বা startup সমস্যা সমাধানে PostgreSQL data directory মুছবেন না।',
      },
    ],
  },
  {
    id: 'ui',
    title: '৪. ইউজার ইন্টারফেস ও ফিচার গাইড',
    blocks: [
      {
        kind: 'image',
        src: '/docs/screen-public.png',
        alt: 'site ও target-এর অবস্থা-সহ PulseMonitor public status পেজ',
        caption:
          'Public status read-only এবং নিজে থেকে refresh হয়। ছবিতে documentation-এর জন্য তৈরি synthetic data রয়েছে।',
      },
      {
        kind: 'table',
        table: {
          headers: ['নেভিগেশন গ্রুপ', 'পেজ', 'উদ্দেশ্য ও প্রধান কাজ'],
          rows: [
            [
              'Overview',
              'Public status',
              'লগইন ছাড়া দেখা যায় এবং read-only। Configured site বেছে তার group ও target দেখুন; প্রতি ৫ সেকেন্ডে status refresh হয়। Hardening থেকে public visibility বন্ধ করা যায়।',
            ],
            [
              'Overview',
              'Console',
              'Live legacy host-monitor dashboard। Host search, add/edit/delete, host list import, বর্তমান state/latency/loss দেখা, host details খোলা ও statistics reset করা যায়। Console device স্বয়ংক্রিয়ভাবে Targets-এ যোগ হয় না।',
            ],
            [
              'Monitor',
              'Targets',
              'আলাদা target inventory পরিচালনা করুন: protocol/port, probe interval/timeout, site, tag, DSCP/DF, ঐচ্ছিক DNS check, enablement ও alert profile। Console device যোগ করতে Add target picker থেকে নিজে নির্বাচন করুন।',
            ],
            [
              'Monitor',
              'Groups & sites',
              'Hierarchical site ও device group তৈরি/সম্পাদনা, parent ও description নির্ধারণ, group-এ target এবং site-এ group যুক্ত করুন। আলাদা Site view-এর জন্য page switcher ব্যবহার করুন।',
            ],
            [
              'Monitor',
              'Site view',
              'একটি site বেছে diagram বা expandable tree-তে target health দেখুন। এখানে কেবল দেখা যায়; site, group ও membership বদলাতে Groups & sites-এ যান।',
            ],
            [
              'Monitor',
              'Alerts',
              'Incidents tab-এ firing/resolved অবস্থা ও severity filter, duration/evidence/suppression দেখা এবং active incident acknowledge করা যায়। Manage alerts-এ rule, maintenance window, dependency ও monitor-health control আছে।',
            ],
            [
              'Monitor',
              'Logs',
              'Console host-এর outage history; সাধারণ application log নয়। Host এবং open/closed state filter করে down/up সময় ও duration তুলনা করুন।',
            ],
            [
              'Monitor',
              'Reports',
              'সব target, group, site বা একটি target-এর জন্য নির্বাচিত সময়সীমায় availability/SLA report তৈরি, export ও scheduled delivery তৈরি/পরিচালনা করুন।',
            ],
            [
              'Monitor',
              'Observability',
              'SNMP v2c/v3 polling profile কনফিগার, SNMP trap ও syslog event দেখুন। Pattern rule matching event-কে incident-এ রূপ দিতে পারে; sample দেখতে target নির্বাচন করুন।',
            ],
            [
              'Manage',
              'IP Address Management',
              'Managed IPv4/IPv6 prefix, generated address record, ISP/customer assignment, upstream provenance, bulk import, subnet operation, utilization, lease alert, IANA reference ও change history পরিচালনা করুন।',
            ],
            [
              'Manage',
              'Configuration',
              'যাচাই করা host key-সহ SSH credential সংরক্ষণ, device configuration backup, snapshot/diff দেখা, এবং authenticated Windows/Linux server agent enroll/revoke করুন।',
            ],
            [
              'Manage',
              'Topology',
              'Remote probe worker enroll/revoke, target assign, dependency model, affected subtree হিসাব এবং live topology node সাজান।',
            ],
            [
              'Manage',
              'Automation',
              'Scope-যুক্ত API token তৈরি, rotate ও revoke করুন। Token-এ read, target-write, alert-write, metrics-read বা export scope থাকতে পারে; secret শুধু create/rotate করার সময় দেখা যায়।',
            ],
            [
              'System',
              'Users',
              'User তৈরি, edit, disable ও delete; admin/operator/viewer role এবং optional site scope; TOTP চালু/বন্ধ; ঐচ্ছিক LDAP/Active Directory authentication কনফিগার করুন।',
            ],
            [
              'System',
              'Hardening',
              'Public status ও firewall policy, scheduled encrypted database backup, backup retention ও log rotation নিয়ন্ত্রণ; backup তৈরি বা verified backup restore করুন।',
            ],
            [
              'System',
              'Settings',
              'Legacy monitoring cadence ও warning threshold, external lookup/resolver policy, monitor service, signed-in user-এর password এবং release check/apply পরিচালনা করুন।',
            ],
            [
              'Tools & help',
              'Network utilities',
              'Subnet calculation, reservation import/export, bounded ICMP/TCP discovery, Wake-on-LAN ও mail-health check চালান। পূর্ণ managed-prefix inventory-এর জন্য IP Address Management ব্যবহার করুন।',
            ],
            [
              'Tools & help',
              'Tools',
              '১৫টি on-demand diagnostic ও lookup tool চালান, result থেকে follow-up tool-এ যান, job result দেখুন এবং যেখানে পাওয়া যায় result copy/export করুন।',
            ],
            [
              'Tools & help',
              'Docs',
              'এই English/Bangla guide পড়ুন, ভাষা বদলান, আটটি অধ্যায়ে যান এবং manual print বা PDF হিসেবে save করুন।',
            ],
            [
              'Top bar',
              'Shared controls',
              'Grouped navigation, theme, monitoring service state, live-channel state ও sign out। Admin ছাড়া অন্য user Users destination দেখতে পান না।',
            ],
          ],
        },
      },
      {
        kind: 'image',
        src: '/docs/screen-console.png',
        alt: 'PulseMonitor Console monitoring dashboard',
        caption:
          'Synthetic documentation data-সহ Console overview। Console host আলাদাভাবে Targets-এ যোগ না করা পর্যন্ত সেখানে দেখায় না।',
      },
      {
        kind: 'image',
        src: '/docs/screen-targets.png',
        alt: 'PulseMonitor Targets পেজ',
        caption:
          'Synthetic example-সহ Targets inventory; target membership ও probe setting আলাদাভাবে পরিচালিত হয়।',
      },
      {
        kind: 'image',
        src: '/docs/screen-inventory.png',
        alt: 'Groups and sites management পেজ',
        caption:
          'Synthetic documentation data-তে site/group hierarchy ও target membership দেখানো হয়েছে; Site view খুলতে page switcher ব্যবহার করুন।',
      },
      {
        kind: 'image',
        src: '/docs/screen-site-view.png',
        alt: 'Group-সহ target health দেখানো Site view',
        caption:
          'Site view-তে নির্বাচিত site ও তার group diagram বা tree-তে দেখা যায়; নাম ও address synthetic example।',
      },
      { kind: 'heading', text: 'স্ট্যাটাস কীভাবে বুঝবেন' },
      {
        kind: 'bullets',
        items: [
          'Up: সর্বশেষ monitoring evaluation স্বাস্থ্যকর।',
          'Degraded: target উত্তর দিচ্ছে, তবে configured warning condition অতিক্রম করেছে।',
          'Down: target configured health criteria পূরণ করেনি; incident ও follow-up diagnostic দিয়ে যাচাই করুন।',
          'Unknown: ব্যবহারযোগ্য সাম্প্রতিক evaluation নেই। Target enabled কি না, monitor চলছে কি না এবং প্রথম probe শেষ হয়েছে কি না দেখুন।',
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
        text: 'Manage → IP Address Management খুলুন। Managed prefixes-এ আপনার প্রতিষ্ঠানের পরিচালিত address space রাখুন। Workspace-এ address table, ISP manager, IANA reference, lease monitoring ও change history-ও আছে। ISP manager-এ customer, source provenance, assignment, import, prefix operation ও report রয়েছে। IANA data reference মাত্র, আপনার allocation-এর তালিকা নয়।',
      },
      {
        kind: 'bullets',
        items: [
          'Prefix-এ CIDR, VRF, source/reference, তারিখ ও site/VLAN দিন। ISP manager → Source blocks-এ upstream/provider provenance ও return obligation সংরক্ষণ করুন।',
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
        caption:
          'Synthetic example-সহ Targets পেজ। Console device শুধু operator নির্বাচন করলেই যোগ হয়।',
      },
      {
        kind: 'bullets',
        items: [
          'Console-এ Add host নির্বাচন করে host-এর তথ্য দিন। এতে শুধু Console device তৈরি হয়; Target তৈরি হয় না।',
          'Targets-এ মনিটর করতে Targets → Add target খুলে "Pick from Console device list (optional)" থেকে নির্বাচন করুন, অথবা manually target লিখুন। Console device বেছে নেওয়াই স্পষ্ট promotion step।',
          'ICMP, TCP connect অথবা UDP বেছে নিন। TCP/UDP target-এ port লাগে। Link ও monitoring objective অনুযায়ী probe interval, timeout ও payload দিন।',
          'প্রয়োজন হলে target site/subnet/tag দিন। Default, Clean/low jitter বা Noisy WAN/wireless alert profile বেছে নিন; rule না বুঝে JSON override বদলাবেন না।',
          'ঐচ্ছিক DNS timing, DF flag ও DSCP পর্যালোচনা করুন। Save করে probe চলার পর target state দেখুন।',
        ],
      },
      {
        kind: 'heading',
        text: 'কাজ ৩: CSV থেকে হোস্ট ইমপোর্ট',
      },
      {
        kind: 'bullets',
        items: [
          'Console খুলে Import নির্বাচন করুন। পুরোনো spreadsheet layout ব্যবহার না করে importer-এ দেখানো format ও column নির্দেশনা অনুসরণ করুন।',
          'ফাইল নির্বাচন করে preview দেখুন। নিশ্চিত করার আগে row error ও duplicate যাচাই করুন।',
          'শুধু মনিটর করতে চান এমন data import করুন; তারপর Console device তৈরি হয়েছে কি না যাচাই করুন।',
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
        caption:
          'External lookup বন্ধ থাকা অবস্থায় grouped Tools workspace; input ফাঁকা এবং কোনো বাস্তব target দেখানো হয়নি।',
      },
      {
        kind: 'bullets',
        items: [
          'Tools খুলে সাইডবার সুইচার থেকে ক্যাটাগরি বেছে নিন (Connectivity, DNS & Mail, Address & Routing, Time & Security)।',
          'নির্বাচিত tool-এ দেখানো hostname, IP, target বা অন্য input দিন; run করে status ও timestamp দেখুন।',
          'যেখানে পাওয়া যায়, result action দিয়ে JSON copy, CSV export, run clear অথবা related IP/Ping/DNS/BGP check-এ pivot করুন।',
          'External lookup default-ভাবে বন্ধ। Settings → Lookup tools-এ master outbound switch এবং আলাদা RDAP/remote-port-scan control আছে; চালু করলে queried destination external resolver বা registry-তে যেতে পারে।',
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
        caption: 'Synthetic incident দিয়ে alert filter, state ও Acknowledge action দেখানো হয়েছে।',
      },
      {
        kind: 'bullets',
        items: [
          'Alerts → Incidents খুলে Firing/Resolved এবং Critical/Warning filter দিন।',
          'Rule, target, severity, খোলার সময়, duration, sample count, peak value ও suppression দেখুন।',
          'দায়িত্ব নিলে Acknowledge করুন। এতে ওই incident-এর পরবর্তী automatic escalation বন্ধ হয়।',
          'Tools থেকে উপযুক্ত check চালান; নিজের ticket-এ incident ID, timestamp ও result/path hash লিখুন।',
          'Alert rule-এর clear window পূরণ হলে firing incident resolve হয়; resolved row পরে দেখা যায়।',
        ],
      },
      {
        kind: 'heading',
        text: 'কাজ ৬: রক্ষণাবেক্ষণ ও পুনরুদ্ধার',
      },
      {
        kind: 'bullets',
        items: [
          'Alerts → Manage alerts-এ target বা site scope এবং সঠিক start/end time দিয়ে maintenance window তৈরি করুন। সময়কালে incident-এর suppression indicator দেখুন।',
          'কাজের পর server-এ PulseMonitorDatabase ও PulseMonitor service চলছে কি না নিশ্চিত করুন।',
          'Server থেকেই loopback-only /healthz পরীক্ষা করুন; app-এ live connection ও নতুন healthy sample দেখুন।',
          'Incident history মুছবেন বা হাতে বন্ধ করবেন না; alert-এর clear criteria incident resolve করবে।',
        ],
      },
      {
        kind: 'heading',
        text: 'কাজ ৭: site ও group সাজানো',
      },
      {
        kind: 'image',
        src: '/docs/screen-inventory.png',
        alt: 'Groups and sites management workspace',
        caption: 'Dedicated management page ও page switcher-এর synthetic example।',
      },
      {
        kind: 'bullets',
        items: [
          'Monitor → Groups & sites খুলুন। Site তৈরি করে এক বা একাধিক device group তৈরি করুন; parent নির্বাচন করে hierarchy বানান।',
          'Group-এর Manage action দিয়ে target assign করুন। Site-এর Manage action দিয়ে group যুক্ত করুন। Inventory বদলালে description ও parent relationship হালনাগাদ করুন।',
          'Page switcher দিয়ে Site view খুলুন, site নির্বাচন করুন, তারপর Diagram বা Tree বেছে নিন। এখানে up/degraded/down/unknown ও paused target summary দেখা যায়; membership edit করা যায় না।',
          'লগআউট অবস্থায় Public status page-এ শুধু প্রকাশযোগ্য site/group/target রাখুন এবং sign out করে পেজ পরীক্ষা করুন।',
        ],
      },
      {
        kind: 'heading',
        text: 'কাজ ৮: SLA report তৈরি ও export',
      },
      {
        kind: 'image',
        src: '/docs/screen-reports.png',
        alt: 'SLA report builder and scheduled delivery',
        caption: 'Synthetic scheduled report-সহ scope, date range, SLA target ও delivery control।',
      },
      {
        kind: 'bullets',
        items: [
          'Monitor → Reports খুলে all targets, device group, site বা একটি target বেছে নিন।',
          'Start/end time ও SLA target দিন। End অবশ্যই start-এর পরে হতে হবে। Report তৈরি করে availability, excluded maintenance, downtime ও incident দেখুন।',
          'একই query export করতে CSV, PDF বা Excel ব্যবহার করুন। Share করার আগে scope ও time zone যাচাই করুন।',
          'নিয়মিত delivery-র জন্য schedule name, daily/weekly/monthly cadence, report period, delivery time এবং configured channel (email, chat বা page) বেছে নিন। তালিকা থেকে schedule review, disable বা delete করুন।',
        ],
      },
      {
        kind: 'heading',
        text: 'কাজ ৯: SNMP ও syslog evidence সংগ্রহ',
      },
      {
        kind: 'image',
        src: '/docs/screen-observability.png',
        alt: 'SNMP and observability configuration workspace',
        caption:
          'Synthetic SNMP profile, syslog/trap evidence ও pattern rule; কোনো credential দেখানো হয়নি।',
      },
      {
        kind: 'bullets',
        items: [
          'Monitor → Observability খুলে target বেছে নিন। Device-এর অনুমোদিত credential ও compatible security setting দিয়ে SNMP v2c বা v3 profile save করুন।',
          'CPU, memory ও unknown OID-এর recent sample দেখুন। Target বা credential বদলালে profile delete করা যায়।',
          'Recent syslog event ও SNMP trap দেখুন। Expression intended event match করে নিশ্চিত হওয়ার পর pattern rule তৈরি করুন; source ও severity নির্বাচন করুন।',
          'Community, username এবং authentication/privacy key credential হিসেবে ধরুন। Ticket, screenshot বা source control-এ দেবেন না।',
        ],
      },
      {
        kind: 'heading',
        text: 'কাজ ১০: নিরাপদে Network utilities ব্যবহার',
      },
      {
        kind: 'image',
        src: '/docs/screen-network-utilities.png',
        alt: 'Network utilities workspace',
        caption:
          'Synthetic reservation data-সহ subnet, discovery, Wake-on-LAN ও mail-health utility।',
      },
      {
        kind: 'bullets',
        items: [
          'Subnet হিসাবের জন্য CIDR লিখে Calculate করুন। Legacy reservation list-এর জন্য import/export ব্যবহার করুন; governed prefix/address record-এর জন্য IP Address Management ব্যবহার করুন।',
          'Discovery-তে অনুমোদিত CIDR দিন, ICMP বা TCP বেছে নিন (TCP হলে port-ও দিন), তারপর bounded sweep চালান। Responsive address review করে Add target ব্যবহার করুন; discovery নিজে target তৈরি করে না।',
          'Wake-on-LAN পাঠানোর আগে MAC ও অনুমোদিত subnet নিশ্চিত করুন। Magic packet পৌঁছানোর জন্য উপযুক্ত network broadcast path দরকার।',
          'Mail health-এ domain দিন; চাইলে DKIM selector ও source IP দিন। SPF/DMARC, optional DKIM এবং blocklist evidence দেখুন; partial result-কে pass ভাববেন না।',
        ],
      },
      {
        kind: 'heading',
        text: 'কাজ ১১: Configuration, Topology ও Automation',
      },
      {
        kind: 'bullets',
        items: [
          'Configuration: target, supported vendor ও SSH account নির্বাচন করুন; যাচাই করা SSH host key pin করুন, profile save করে backup চালান। Snapshot status/diff দেখুন; আর বিশ্বাসযোগ্য নয় এমন server agent revoke করুন।',
          'Topology: region, stale timeout ও নির্দিষ্ট target assignment দিয়ে remote probe enroll করুন; enrollment token নিরাপদে রাখুন। Dependency edge যোগ, affected subtree হিসাব এবং node drag করে সাজান।',
          'Automation: প্রয়োজনীয় সর্বনিম্ন scope ও সম্ভব হলে expiry-সহ API token তৈরি করুন। Create/rotate-এ secret কপি করে অনুমোদিত secret manager-এ রাখুন; ফাঁস হলে বা ব্যবহার না হলে rotate/revoke করুন।',
          'Metrics enabled এবং token-এ metrics:read থাকলেই /api/metrics ব্যবহার করুন; export endpoint-এর জন্য export scope লাগে।',
        ],
      },
      {
        kind: 'heading',
        text: 'কাজ ১২: User, Hardening ও Settings',
      },
      {
        kind: 'image',
        src: '/docs/screen-system.png',
        alt: 'PulseMonitor system administration page',
        caption: 'Synthetic configuration value-সহ Settings page; কোনো secret দেখানো হয়নি।',
      },
      {
        kind: 'bullets',
        items: [
          'Users: account তৈরি করে least-privileged role ও optional site scope দিন; উপযুক্ত হলে TOTP enrollment করান। Directory authentication-এর উপর নির্ভর করার আগে সীমিত account দিয়ে পরিবর্তন পরীক্ষা করুন।',
          'Hardening: Public status চালু থাকবে কি না ঠিক করুন, backup ও log-rotation policy সেট করুন, backup তৈরি করে verification নিশ্চিত করুন। Restore-এর আগে নির্বাচিত backup ও recovery plan যাচাই করুন।',
          'Settings: timing preset দিয়ে শুরু করুন অথবা interval, retry, timeout, failure threshold ও warning threshold ঠিক করুন। Save করলে প্রয়োগ হয়; probe frequency বাড়ানোর আগে estimated detection delay দেখুন।',
          'Lookup tools: প্রয়োজন না থাকলে master switch বন্ধ রাখুন। অনুমোদিত কাজ ছাড়া RDAP বা public port scan চালু করবেন না; external query-তে queried data বাইরের service-এ প্রকাশ পায়।',
          'Password বদলানোর পর নতুন password দিয়ে আবার sign in করুন। Update check করে release instruction মেনে চলুন; database migration চলার সময় বন্ধ করবেন না।',
        ],
      },
    ],
  },
  {
    id: 'operations',
    title: '৬. টেকনিক্যাল আর্কিটেকচার, কনফিগারেশন ও অপারেশন',
    blocks: [
      { kind: 'heading', text: 'সিস্টেমের প্রধান অংশ' },
      {
        kind: 'bullets',
        items: [
          'React web interface স্থানীয় FastAPI application পরিবেশন করে। Signed-in পেজ API ও live WebSocket channel ব্যবহার করে monitoring update পায়।',
          'FastAPI application authentication, Console host, Targets, import, incident/history API, network tool এবং administration feature পরিচালনা করে।',
          'PulseMonitor Windows service API ও monitoring process চালায়; PulseMonitorDatabase bundled local PostgreSQL চালায়। Installer Windows DPAPI দিয়ে database connection configuration সুরক্ষিত রাখে। PostgreSQL client-facing service হিসেবে প্রকাশ করার জন্য নয়।',
          'Console host ও Target আলাদা inventory/workflow। Operator আলাদাভাবে Add target না করলে Console host Target হয় না।',
        ],
      },
      { kind: 'heading', text: 'Request, monitoring ও data flow' },
      {
        kind: 'bullets',
        items: [
          'Monitor enabled host/target-এ probe চালিয়ে ফলাফল PostgreSQL-এ লেখে। Signed-in পেজ live channel-এ update পায়; Public status read-only endpoint-এ প্রতি ৫ সেকেন্ডে poll করে।',
          'Alert rule configured metric ও সময়সীমা যাচাই করে। Incident acknowledge করা যায়, clear criteria পূরণ হলে resolve হয়, অথবা maintenance/dependency policy-তে suppressed দেখায়।',
          'Report নির্বাচিত scope ও সময়সীমার target availability সারসংক্ষেপ করে; maintenance period হিসাব থেকে বাদ পড়ে।',
          'Data volume monitored object-এর সংখ্যা, probe interval ও configured retention-এর উপর নির্ভর করে। নির্দিষ্ট retention ধরে না নিয়ে database ও free disk পর্যবেক্ষণ করুন এবং installed retention status দেখুন।',
        ],
      },
      { kind: 'heading', text: 'Web transport, authentication ও permission' },
      {
        kind: 'bullets',
        items: [
          'PulseMonitor default-ভাবে HTTPS পরিবেশন করে। Default certificate self-signed; উপযুক্ত certificate install/trust না করা পর্যন্ত browser warning স্বাভাবিক। PINGMONITOR_SSL_CERTFILE ও PINGMONITOR_SSL_KEYFILE দিয়ে PEM certificate ও key দিতে পারেন।',
          'Installer default TCP 59698 এবং listener address/port নির্বাচন করতে দেয়। Firewall access অনুমোদিত client network-এ সীমিত রাখুন; unauthenticated public page বা admin console সরাসরি Internet-এ প্রকাশ করবেন না।',
          'Root Public status page ও Login-এ authentication লাগে না। Console এবং management route-এ session লাগে। Role হলো admin, operator ও viewer; administrator site scope, TOTP এবং optional LDAP/Active Directory কনফিগার করতে পারেন।',
          '/healthz operational endpoint শুধু loopback থেকে চলে এবং database ও active engine readiness জানায়। PulseMonitor host থেকে পরীক্ষা করুন; remote 404 ইচ্ছাকৃত। Signed-in /api/health শুধু API response নিশ্চিত করে।',
          'Application log ও service failure installation-এর service/data log এবং Windows Event Viewer থেকে পরীক্ষা করুন। In-app Logs পেজ host outage history দেখায়, process log নয়।',
        ],
      },
      { kind: 'heading', text: 'Monitoring ও lookup configuration' },
      {
        kind: 'bullets',
        items: [
          'Settings-এ Fast, Balanced ও Low-noise preset, probe interval, retry, timeout, failure threshold এবং warning latency/loss value আছে। Save করলে settings সঙ্গে সঙ্গে কার্যকর হয়; probe আরও ঘন করার আগে estimated time-to-Down দেখুন।',
          'Outbound lookup default-ভাবে বন্ধ। External-lookup master switch, RDAP/Whois switch এবং remote-port-scan switch আলাদা। Lookup চালালে query করা hostname/IP configured resolver বা third-party service-এ প্রকাশ পেতে পারে।',
          'DNS primary/secondary resolver ও default SNTP server configure করা যায়। IPinfo token app-এর protected credential mechanism-এ সংরক্ষিত হয়; screenshot বা issue report-এ token দেবেন না।',
          'Monitoring-service control background monitoring pause/resume করে; web dashboard বা lookup tool বন্ধ করে না।',
        ],
      },
      { kind: 'heading', text: 'Backup, upgrade ও recovery' },
      {
        kind: 'bullets',
        items: [
          'Hardening থেকে scheduled encrypted database backup চালু, interval ও retention count নির্বাচন, log-rotation limit সেট, on-demand backup তৈরি এবং verified backup restore করা যায়। Scheduled backup default-ভাবে বন্ধ।',
          'Application file প্রতিস্থাপনের আগে upgrade installer database backup নেয়। আলাদা protected/off-host copy রাখুন এবং recovery path নিয়মিত যাচাই করুন।',
          'Upgrade-এর আগে installed version ও release source লিখে রাখুন, release note দেখুন এবং maintenance window ঠিক করুন। পরে sign-in, service state, local /healthz ও নতুন monitoring sample যাচাই করুন।',
          'Restore পুরো database-এর recovery action। এগোনোর আগে নির্বাচিত backup, সম্ভাব্য data-loss point ও operator approval নিশ্চিত করুন।',
        ],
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
          headers: ['লক্ষণ', 'সম্ভাব্য কারণ', 'করণীয়'],
          rows: [
            [
              'Browser certificate warning দেখায়',
              'Default HTTPS certificate self-signed অথবা certificate-এর নাম address-এর সঙ্গে মেলে না।',
              'Administrator-এর সঙ্গে address ও certificate যাচাই করুন। অনুমোদিত certificate install/trust করুন; অপ্রত্যাশিত certificate বা hostname mismatch উপেক্ষা করবেন না।',
            ],
            [
              'Dashboard খোলে না',
              'ভুল scheme/address/port, listener binding, firewall অথবা service বন্ধ।',
              'Configured address ও port-এ https:// ব্যবহার করুন। Server থেকে PulseMonitor service ও loopback /healthz দেখুন; client network firewall-এ অনুমোদিত কি না নিশ্চিত করুন।',
            ],
            [
              'Remote /healthz 404 দেয়',
              'Operational health probe loopback-এ সীমাবদ্ধ।',
              'PulseMonitor host থেকেই /healthz চালান। Remote 404 ইচ্ছাকৃত; দূর থেকে পরীক্ষা করতে authenticated UI/API ব্যবহার করুন।',
            ],
            [
              'Page খোলে, কিন্তু Offline বা পুরোনো status',
              'Live WebSocket reconnect করছে অথবা monitoring process বন্ধ।',
              'Top-bar state, PulseMonitor service এবং local /healthz দেখুন। Service সুস্থ হওয়ার পর আবার চেষ্টা করুন; পুরোনো value-কে বর্তমান ভাববেন না।',
            ],
            [
              'Targets-এ Console device দেখা যাচ্ছে না',
              'দুই inventory ইচ্ছাকৃতভাবে আলাদা; Console host যোগ করলে স্বয়ংক্রিয়ভাবে Target হয় না।',
              'Targets → Add target খুলে Console device নিজে নির্বাচন করুন, অথবা target manually লিখুন। Save করার আগে protocol ও probe setting যাচাই করুন।',
            ],
            [
              'IP reservation লোড হয় না / server 500 দেয়',
              'Reservation API request ব্যর্থ; UI error একা দেখে input, database না service—কারণ বোঝা যায় না।',
              'একবার retry করে server-এর local health নিশ্চিত করুন। CIDR যাচাই করে একই সময়ের PulseMonitor service/database log দেখুন। Database delete/recreate করবেন না। সমস্যা থাকলে sanitized error ও request detail দিন।',
            ],
            [
              'External lookup disabled বা unavailable',
              'Lookup policy বন্ধ, নির্দিষ্ট sub-option বন্ধ অথবা outbound DNS/HTTPS blocked।',
              'Settings → Lookup tools-এ master ও প্রাসঙ্গিক RDAP/remote-scan option দেখুন। Resolver ও outbound connectivity যাচাই করুন; অনুমোদিত target ছাড়া remote scan চালাবেন না।',
            ],
            [
              'Traceroute-এ * দেখা যায় বা PMTUD timeout',
              'Router বা destination ICMP filter/rate-limit করে অথবা path-এ MTU blackhole আছে।',
              'Known service port-এ TCP timing ব্যবহার করুন; সম্ভব হলে ছোট/বড় DF ও non-DF ফল তুলনা করুন। পরে hop reply এলে মাঝের hop-এর নীরবতাকে একা failure প্রমাণ ভাববেন না।',
            ],
            [
              'TOTP code গ্রহণ করে না',
              'Code মেয়াদ শেষ, authenticator account ভুল অথবা server/device clock আলাদা।',
              'সঠিক PulseMonitor account-এর বর্তমান code দিন ও time synchronization দেখুন। দরকার হলে administrator-কে TOTP reset/re-enroll করতে বলুন।',
            ],
            [
              'SNMP sample নেই',
              'Target reachability, SNMP version/credential, agent access policy বা profile ভুল।',
              'Target ও device SNMP setting যাচাই করুন, matching v2c/v3 profile ব্যবহার করুন, server থেকে UDP 161 পৌঁছায় কি না দেখুন এবং profile error পড়ুন।',
            ],
          ],
        },
      },
      { kind: 'heading', text: 'সাধারণ প্রশ্ন' },
      {
        kind: 'bullets',
        items: [
          'PulseMonitor-এর Internet লাগে? Reachable internal target probe করতে লাগে না। Release check, IANA synchronization ও optional external lookup-এর জন্য outbound access দরকার।',
          'ICMP block করা host monitor করা যায়? পরিচিত open service port-এ TCP target ব্যবহার করুন; TCP connect check application-level health প্রমাণ করে না।',
          'Backup কোথায় পরিচালিত হয়? System → Hardening-এ scheduled encrypted backup configure, তৈরি, verification/checksum দেখা এবং verified copy restore করুন। Protected off-host copy-ও রাখুন।',
          'Public status page প্রকাশ করা যাবে? এটি unauthenticated ও read-only, তবে configured site/group/target name ও health প্রকাশ করে। Network access সীমিত রাখুন এবং দরকার না হলে বন্ধ করুন।',
          'Lookup-এ partial data কেন? Provider/family আলাদাভাবে ব্যর্থ হতে পারে। Per-source status, resolver ও error দেখুন; partial result-কে সম্পূর্ণ ফল ভাববেন না।',
          'Console device কি Target হিসেবে স্বয়ংক্রিয়ভাবে monitor হয়? না। Targets → Add target থেকে নিজে যোগ করুন।',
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
          'প্রজেক্ট issue tracker: https://github.com/intrex-digital/ping-monitor/issues',
          'Official release ও note: https://github.com/intrex-digital/ping-monitor/releases',
          'Installation credential, network policy, backup ও local service access-এর জন্য আপনার PulseMonitor instance-এর দায়িত্বপ্রাপ্ত administrator-এর সঙ্গে যোগাযোগ করুন।',
          'এই manual-এ কোনো vendor response-time commitment, phone number বা support SLA নির্ধারিত নেই। প্রতিষ্ঠানের support ও incident process অনুসরণ করুন।',
        ],
      },
      {
        kind: 'note',
        text: 'Support request-এ PulseMonitor ও Windows version, reproduce করার ধাপ, local /healthz result (host detail sanitize করে), service state, আনুমানিক timestamp/time zone, affected target/job/incident ID এবং sensitive data redacted screenshot দিন। Password, TOTP seed, API token, IPinfo/LDAP/SSH/SNMP secret, session cookie বা unredacted private network diagram দেবেন না।',
      },
    ],
  },
]
