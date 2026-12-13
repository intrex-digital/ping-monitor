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

export const DOC_VERSION = '1.6.2'

export const EN_SECTIONS: readonly DocSection[] = [
  {
    id: 'overview',
    title: '1. Document Control & Overview',
    blocks: [
      {
        kind: 'paragraph',
        text: 'PingMonitor is a self-hosted Windows network-monitoring application. It runs continuous ICMP, TCP and UDP probes, keeps the results in a local PostgreSQL database, and presents the public status page, console, targets, alerts, logs and network tools in one web interface.',
      },
      {
        kind: 'table',
        table: {
          headers: ['Field', 'Detail'],
          rows: [
            ['Tool name', 'PingMonitor'],
            ['Current version', DOC_VERSION],
            ['Release date', '13 December 2026'],
            ['Document status', 'Live'],
            ['Primary maintainer', 'PingMonitor engineering team'],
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
        text: 'PingMonitor is intended for a trusted management network. The console is protected by one administrator password; the public status page is read-only and exposes host names and current states.',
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
          'The local administrator password created during installation.',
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
        alt: 'PingMonitor login screen',
        caption: 'The sign-in screen on a fresh installation.',
      },
      { kind: 'heading', text: 'Install or upgrade' },
      {
        kind: 'bullets',
        items: [
          'Download PingMonitor-Setup.exe from the GitHub Releases page.',
          'Compare the SHA-256 checksum published with the release before running it.',
          'Right-click the installer and choose Run as administrator. Accept the UAC prompt.',
          'Keep the default installation directory unless the machine has a documented reason to change it.',
          'The installer creates the PingMonitor and PingMonitorDatabase services, initialises PostgreSQL and starts the web UI.',
          'Open http://localhost:59698/ and sign in with the administrator password chosen during setup.',
        ],
      },
      { kind: 'heading', text: 'Verify the installation' },
      {
        kind: 'bullets',
        items: [
          'Open http://localhost:59698/healthz. It should report status ready, database true and engine true.',
          'Open Services and confirm PingMonitor and PingMonitorDatabase are Running and set to Automatic.',
          'In PowerShell run: & "C:\\Program Files\\PingMonitor\\PingMonitor\\PingMonitor.exe" --version',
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
              'Shared navigation and live connection state.',
              'Move between Public, Console, Targets, Alerts, Logs, Tools, Docs and Settings; sign out.',
            ],
            [
              'Public',
              'Read-only status page for the operations floor or wall display.',
              'Scan host cards; no changes are possible.',
            ],
            [
              'Console',
              'Main operator dashboard.',
              'Add, edit, delete, reset and inspect hosts; see live loss and latency.',
            ],
            [
              'Targets',
              'Version 2 target inventory with protocol, port and interval fields.',
              'Create targets, inspect state, samples and recent path runs.',
            ],
            [
              'Alerts',
              'Firing and resolved incidents.',
              'Filter, acknowledge, inspect suppression and escalation.',
            ],
            ['Logs', 'Status-event history.', 'Filter by host, state and date.'],
            [
              'Tools',
              'On-demand ping, traceroute, pathping, NSLookup and path diagnostics.',
              'Run a bounded test and read the detailed result.',
            ],
            [
              'Docs',
              'This bilingual technical and operations manual.',
              'Switch English/Bangla, jump to a section, print or save as PDF.',
            ],
            [
              'Settings',
              'Administrator password and application settings.',
              'Change the password; review operational preferences.',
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
          'Open Console or Targets and choose Add target.',
          'Enter a clear description, the DNS name or IP address, and the site/subnet.',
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
        caption: 'Tools page: ping, traceroute, pathping, NSLookup and path diagnostics.',
      },
      {
        kind: 'bullets',
        items: [
          'Open Tools and enter the target address.',
          'Ping sends up to 20 echo requests; Traceroute raises TTL; Pathping repeats probes per hop; NSLookup resolves all IPv4 addresses.',
          'For advanced evidence choose a target in Path diagnostics and run MTR, PMTUD or TCP timing.',
          'Read the summary and packet/hop table, not only the final word Finished. A 100% loss result with stars means no TTL-expired replies reached the worker.',
          'If ICMP is silent, use Path diagnostics fallback evidence (TCP/DNS) before declaring the host dead.',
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
          'After the change, verify PingMonitorDatabase and PingMonitor services are Running.',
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
          'PostgreSQL 17: local database, bundled and managed by the PingMonitorDatabase service.',
          'WinSW services: PingMonitor (web/API/engine) and PingMonitorDatabase (PostgreSQL).',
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
          'Services: PingMonitor and PingMonitorDatabase, both Automatic and Running.',
          'Health endpoint: http://localhost:59698/healthz reports ready, database and engine.',
          'Application logs are under the PingMonitor data directory; Windows Event Viewer records service start failures.',
          'If the UI loads but values stop, check the top-bar Live indicator and the PingMonitor service before restarting PostgreSQL.',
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
              'Use the current administrator password; if unknown, reset it from an elevated shell with PingMonitor.exe --set-admin-password --password-file.',
            ],
            [
              'UI opens but all values are stale',
              'WebSocket disconnected or engine stopped',
              'Check the Live indicator, then Services: PingMonitor must be Running. Open /healthz.',
            ],
            [
              'Healthz says database false',
              'PostgreSQL service stopped or disk full',
              'Check PingMonitorDatabase and free disk space; restart the database service, then PingMonitor.',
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
          'Does PingMonitor need Internet access? No for monitoring; it is self-hosted. Internet access is only needed to download releases or optional ASN enrichment.',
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
        text: 'PingMonitor একটি স্ব-হোস্টেড Windows নেটওয়ার্ক মনিটরিং অ্যাপ্লিকেশন। এটি নিয়মিত ICMP, TCP ও UDP প্রোব চালায়, ফলাফল স্থানীয় PostgreSQL ডেটাবেসে রাখে এবং পাবলিক স্ট্যাটাস পেজ, কনসোল, টার্গেট, অ্যালার্ট, লগ ও নেটওয়ার্ক টুলস একই ওয়েব ইন্টারফেসে দেখায়।',
      },
      {
        kind: 'table',
        table: {
          headers: ['বিবরণ', 'তথ্য'],
          rows: [
            ['টুলের নাম', 'PingMonitor'],
            ['বর্তমান ভার্সন', DOC_VERSION],
            [
              'প্রকাশের তারিখ',
              '১৩ ডিসেম্বর ২০২৬',
            ],
            ['ডকুমেন্টের অবস্থা', 'চালু'],
            [
              'দায়িত্বপ্রাপ্ত দল',
              'PingMonitor ইঞ্জিনিয়ারিং দল',
            ],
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
        text: 'PingMonitor বিশ্বস্ত ম্যানেজমেন্ট নেটওয়ার্কের জন্য। কনসোল একটি অ্যাডমিন পাসওয়ার্ড দিয়ে সুরক্ষিত; পাবলিক পেজ শুধু পড়ার জন্য এবং হোস্টের নাম ও বর্তমান অবস্থা দেখায়।',
      },
    ],
  },
  {
    id: 'requirements',
    title:
      '২. সিস্টেম রিকোয়ারমেন্ট ও পূর্বশর্ত',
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
            [
              'অপারেটিং সিস্টেম',
              'Windows 10/11 x64',
              'Windows 11 x64, হালনাগাদ',
            ],
            ['প্রসেসর', '২ কোর, ২.০ GHz', '৪ কোর'],
            ['র‍্যাম', '৪ জিবি', '৮ জিবি'],
            [
              'খালি ডিস্ক',
              '১ জিবি + ডেটাবেস বৃদ্ধি',
              'দীর্ঘ সংরক্ষণের জন্য ২০ জিবি বা বেশি',
            ],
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
          'ইনস্টলেশনের সময় নির্ধারিত স্থানীয় অ্যাডমিন পাসওয়ার্ড।',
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
        alt: 'PingMonitor লগইন স্ক্রিন',
        caption: 'নতুন ইনস্টলেশনের লগইন স্ক্রিন।',
      },
      { kind: 'heading', text: 'ইনস্টল বা আপগ্রেড' },
      {
        kind: 'bullets',
        items: [
          'GitHub Releases পেজ থেকে PingMonitor-Setup.exe ডাউনলোড করুন।',
          'চালানোর আগে প্রকাশিত SHA-256 চেকসামের সাথে মিলিয়ে নিন।',
          'ইনস্টলারে right-click করে Run as administrator নির্বাচন করুন এবং UAC অনুমোদন করুন।',
          'বিশেষ কারণে না হলে ডিফল্ট ইনস্টলেশন ফোল্ডার রাখুন।',
          'ইনস্টলার PingMonitor ও PingMonitorDatabase সার্ভিস তৈরি করে, PostgreSQL প্রস্তুত করে এবং ওয়েব UI চালু করে।',
          'http://localhost:59698/ খুলে সেটআপে দেওয়া অ্যাডমিন পাসওয়ার্ড দিয়ে লগইন করুন।',
        ],
      },
      { kind: 'heading', text: 'ইনস্টলেশন যাচাই' },
      {
        kind: 'bullets',
        items: [
          'http://localhost:59698/healthz খুলুন। status ready, database true ও engine true থাকা উচিত।',
          'Services-এ PingMonitor ও PingMonitorDatabase Running এবং Automatic কি না দেখুন।',
          'PowerShell-এ চালান: & "C:\\Program Files\\PingMonitor\\PingMonitor\\PingMonitor.exe" --version',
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
        caption:
          'পাবলিক স্ট্যাটাস পেজ: সবাই দেখতে পারে, পরিবর্তন করা যায় না।',
      },
      {
        kind: 'table',
        table: {
          headers: [
            'স্ক্রিন / অংশ',
            'বিবরণ',
            'প্রধান কাজ',
          ],
          rows: [
            [
              'টপ বার',
              'সব পেজের উপরের নেভিগেশন ও লাইভ সংযোগের অবস্থা।',
              'Public, Console, Targets, Alerts, Logs, Tools, Docs, Settings-এ যাওয়া; সাইন আউট।',
            ],
            [
              'Public',
              'সবার জন্য read-only স্ট্যাটাস পেজ।',
              'হোস্টের বর্তমান অবস্থা দেখা; কোনো পরিবর্তন নয়।',
            ],
            [
              'Console',
              'মূল অপারেটর ড্যাশবোর্ড।',
              'হোস্ট যোগ/সম্পাদন/মুছে ফেলা, রিসেট, লস ও লেটেন্সি দেখা।',
            ],
            [
              'Targets',
              'প্রোটোকল, পোর্ট ও ইন্টারভালসহ টার্গেট তালিকা।',
              'টার্গেট তৈরি, স্টেট, স্যাম্পল ও পাথ রান দেখা।',
            ],
            [
              'Alerts',
              'চলমান ও সমাধান হওয়া ইনসিডেন্ট।',
              'ফিল্টার, অ্যাকনলেজ, সাপ্রেশন ও এসকেলেশন দেখা।',
            ],
            [
              'Logs',
              'স্টেট পরিবর্তনের ইতিহাস।',
              'হোস্ট, স্টেট ও তারিখ দিয়ে ফিল্টার।',
            ],
            [
              'Tools',
              'পিং, ট্রেসারুট, পাথপিং, NSLookup ও পাথ ডায়াগনস্টিক।',
              'সীমিত সময়ের টেস্ট চালিয়ে বিস্তারিত ফল দেখা।',
            ],
            [
              'Docs',
              'এই দ্বিভাষিক টেকনিক্যাল ও অপারেশন ম্যানুয়াল।',
              'English/বাংলা বদল, সেকশনে যাওয়া, প্রিন্ট/PDF।',
            ],
            [
              'Settings',
              'অ্যাডমিন পাসওয়ার্ড ও সেটিংস।',
              'পাসওয়ার্ড পরিবর্তন ও অপারেশনাল পছন্দ।',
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
          'প্রোটোকল, পোর্ট, ইন্টারভাল ও অ্যালার্ট প্রোফাইলসহ Targets পেজ।',
      },
      {
        kind: 'bullets',
        items: [
          'Console বা Targets-এ Add target নির্বাচন করুন।',
          'পরিচ্ছন্ন নাম, DNS নাম বা IP এবং সাইট/সাবনেট দিন।',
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
        caption:
          'Tools পেজ: পিং, ট্রেসারুট, পাথপিং, NSLookup ও পাথ ডায়াগনস্টিক।',
      },
      {
        kind: 'bullets',
        items: [
          'Tools খুলে টার্গেটের ঠিকানা দিন।',
          'Ping সর্বোচ্চ ২০টি echo পাঠায়; Traceroute TTL বাড়ায়; Pathping প্রতি হপে প্রোব পুনরাবৃত্তি করে; NSLookup সব IPv4 ঠিকানা দেখায়।',
          'বিস্তারিত প্রমাণের জন্য Path diagnostics-এ টার্গেট নির্বাচন করে MTR, PMTUD বা TCP timing চালান।',
          'শুধু Finished নয়, সারসংক্ষেপ ও হপ টেবিল পড়ুন। তারকা চিহ্নসহ ১০০% loss মানে TTL-expired রিপ্লাই পৌঁছায়নি।',
          'ICMP নীরব হলে হোস্ট মৃত ঘোষণার আগে Path diagnostics-এর TCP/DNS ফল ব্যবহার করুন।',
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
        caption:
          'ডিডুপ্লিকেট ইনসিডেন্ট ও Acknowledge বাটনসহ Alerts পেজ।',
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
          'পরিবর্তনের পর PingMonitorDatabase ও PingMonitor সার্ভিস Running কি না দেখুন।',
          '/healthz ও Live indicator দেখুন, তারপর প্রথম সুস্থ স্যাম্পল নিশ্চিত করুন।',
          'ইনসিডেন্ট হাতে বন্ধ করবেন না; clear criteria-ই এটি resolve করবে।',
        ],
      },
    ],
  },
  {
    id: 'operations',
    title:
      '৬. টেকনিক্যাল আর্কিটেকচার, কনফিগারেশন ও অপারেশন',
    blocks: [
      { kind: 'heading', text: 'মূল অংশ' },
      {
        kind: 'bullets',
        items: [
          'React single-page application, স্থানীয় API প্রসেস পরিবেশন করে; লাইভ WebSocket দিয়ে স্ট্যাটাস ও টুল আউটপুট আসে।',
          'FastAPI: authentication, host/target CRUD, import, history, alerts, tools ও diagnostics।',
          'Windows monitor engine: নির্ধারিত ICMP/TCP/UDP প্রোব, ingestion, rollup ও alert evaluation।',
          'PostgreSQL 17: স্থানীয় ডেটাবেস, PingMonitorDatabase সার্ভিস পরিচালিত।',
          'WinSW: PingMonitor (web/API/engine) ও PingMonitorDatabase।',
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
          'Services: PingMonitor ও PingMonitorDatabase, দুটোই Automatic ও Running।',
          'Health: http://localhost:59698/healthz - ready, database ও engine দেখায়।',
          'অ্যাপ্লিকেশন লগ PingMonitor data ফোল্ডারে; service start ব্যর্থতা Windows Event Viewer-এ থাকে।',
          'UI খুলছে কিন্তু মান থেমে গেলে Live indicator ও PingMonitor সার্ভিস দেখুন; PostgreSQL restart করার আগে কারণ জানুন।',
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
          headers: [
            'সমস্যা',
            'সম্ভাব্য কারণ',
            'সমাধান',
          ],
          rows: [
            [
              'পাসওয়ার্ড ভুল দেখাচ্ছে',
              'পুরনো পাসওয়ার্ড নোট বা পাসওয়ার্ড বদলানো হয়েছে',
              'বর্তমান অ্যাডমিন পাসওয়ার্ড ব্যবহার করুন; না জানলে elevated shell-এ PingMonitor.exe --set-admin-password --password-file দিয়ে রিসেট করুন।',
            ],
            [
              'UI খুলছে কিন্তু মান পুরনো',
              'WebSocket বিচ্ছিন্ন বা ইঞ্জিন বন্ধ',
              'Live indicator ও Services দেখুন; PingMonitor Running থাকতে হবে। /healthz খুলুন।',
            ],
            [
              'healthz-এ database false',
              'PostgreSQL বন্ধ বা ডিস্ক পূর্ণ',
              'PingMonitorDatabase ও খালি ডিস্ক দেখুন; ডেটাবেস সার্ভিস তারপর PingMonitor restart করুন।',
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
          'স্থানীয় অ্যাডমিন: যিনি সার্ভিস ইনস্টল করেছেন এবং অ্যাডমিন পাসওয়ার্ড রাখেন।',
          'সময়সূচি: আপনার প্রতিষ্ঠানের নেটওয়ার্ক অপারেশন রোটা অনুসরণ করুন; টুল ২৪/৭ চলে।',
        ],
      },
      { kind: 'heading', text: 'জরুরি সমস্যার ধাপ' },
      {
        kind: 'table',
        table: {
          headers: [
            'ধাপ',
            'পরিধি',
            'প্রতিক্রিয়ার লক্ষ্য',
          ],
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
            [
              'ধাপ ৩ - ইঞ্জিনিয়ারিং',
              'সম্পূর্ণ আউটেজ, ডেটা নষ্ট, নিরাপত্তা ঘটনা',
              '১ ঘণ্টার মধ্যে',
            ],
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
