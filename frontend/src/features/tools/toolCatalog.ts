import {
  Activity,
  Clock,
  Cpu,
  FileSearch,
  Globe,
  Mail,
  Network,
  LocateFixed,
  Radar,
  Route,
  Search,
  Server,
  Shield,
  ShieldAlert,
  Waypoints,
} from 'lucide-react'

import type { ToolName } from '@/types/tools'

export type ActiveToolId = ToolName | 'path_diagnostics'

export interface ToolNavItem {
  readonly id: ActiveToolId
  readonly label: string
  readonly group: 'Connectivity' | 'DNS & Mail' | 'Address & Routing' | 'Time & Security'
  readonly icon: typeof Activity
  readonly description: string
  readonly statusKey?: string
  readonly examples?: readonly string[]
}

export const TOOL_ITEMS: readonly ToolNavItem[] = [
  {
    id: 'ping',
    label: 'Ping',
    group: 'Connectivity',
    icon: Activity,
    description: 'Send bounded ICMP echo requests and inspect per-packet latency and loss.',
    examples: ['1.1.1.1', '8.8.8.8', 'google.com'],
  },
  {
    id: 'traceroute',
    label: 'Traceroute',
    group: 'Connectivity',
    icon: Route,
    description: 'Discover each routing hop using rising ICMP TTL probes.',
    examples: ['1.1.1.1', '8.8.8.8', 'cloudflare.com'],
  },
  {
    id: 'pathping',
    label: 'Pathping',
    group: 'Connectivity',
    icon: Waypoints,
    description: 'Measure loss and latency across repeated hop probes.',
    examples: ['1.1.1.1', '8.8.8.8'],
  },
  {
    id: 'path_diagnostics',
    label: 'Path diagnostics',
    group: 'Connectivity',
    icon: Radar,
    description: 'Run MTR, PMTUD or TCP timing on saved targets.',
  },
  {
    id: 'dns_lookup',
    label: 'DNS lookup',
    group: 'DNS & Mail',
    icon: Search,
    description: 'Query A, AAAA, MX, NS, TXT, CNAME, SOA, PTR, SRV, CAA or ALL records.',
    statusKey: 'dns_lookup',
    examples: ['cloudflare.com', 'google.com', 'github.com'],
  },
  {
    id: 'mx_lookup',
    label: 'MX lookup',
    group: 'DNS & Mail',
    icon: Mail,
    description: 'Query mail exchangers with primary/secondary DNS fallback.',
    statusKey: 'mx_lookup',
    examples: ['gmail.com', 'cloudflare.com', 'microsoft.com'],
  },
  {
    id: 'nslookup',
    label: 'NSLookup',
    group: 'DNS & Mail',
    icon: Server,
    description: 'Resolve IPv4 names through the operating system resolver.',
    examples: ['example.com', 'dns.google', 'one.one.one.one'],
  },
  {
    id: 'ip_lookup',
    label: 'IP lookup',
    group: 'Address & Routing',
    icon: Globe,
    description: 'Combine local scope, IPinfo, RDAP and offline GeoIP evidence.',
    statusKey: 'ip_lookup',
    examples: ['1.1.1.1', '8.8.8.8', 'cloudflare.com'],
  },
  {
    id: 'whatismyip',
    label: 'What is my IP',
    group: 'Address & Routing',
    icon: LocateFixed,
    description: 'Discover the public IPv4 and IPv6 egress addresses of this PulseMonitor server.',
    statusKey: 'whatismyip',
  },
  {
    id: 'domain_whois',
    label: 'Domain Whois',
    group: 'Address & Routing',
    icon: FileSearch,
    description: 'Query RDAP with bounded port-43 fallback.',
    statusKey: 'domain_whois',
    examples: ['example.com', 'cloudflare.com', 'github.com'],
  },
  {
    id: 'bgp_info',
    label: 'BGP information',
    group: 'Address & Routing',
    icon: Network,
    description: 'Explore ASN, propagation, prefixes, peers and WHOIS.',
    statusKey: 'bgp_info',
    examples: ['AS15169', 'AS13335', 'AS3356'],
  },
  {
    id: 'mac_lookup',
    label: 'MAC vendor',
    group: 'Address & Routing',
    icon: Cpu,
    description: 'Resolve bundled IEEE OUI assignments offline.',
    statusKey: 'mac_lookup',
    examples: ['00:1A:2B:3C:4D:5E', 'F0:9F:C2:00:00:01'],
  },
  {
    id: 'sntp_lookup',
    label: 'SNTP time check',
    group: 'Time & Security',
    icon: Clock,
    description: 'Perform bounded read-only SNTP checks.',
    statusKey: 'sntp_pool',
  },
  {
    id: 'port_scan',
    label: 'Port scanner',
    group: 'Time & Security',
    icon: Shield,
    description: 'Run a bounded TCP connect scan on authorized hosts.',
    statusKey: 'port_scan_local',
    examples: ['127.0.0.1'],
  },
  {
    id: 'ip_blacklist',
    label: 'IP blacklist',
    group: 'Time & Security',
    icon: ShieldAlert,
    description: 'Check a public IP against supported DNS blocklists.',
    statusKey: 'ip_blacklist',
    examples: ['8.8.8.8', '1.1.1.1'],
  },
]

export const TOOL_GROUPS = [
  'Connectivity',
  'DNS & Mail',
  'Address & Routing',
  'Time & Security',
] as const

export const VALID_TOOL_IDS = new Set<ActiveToolId>(TOOL_ITEMS.map((item) => item.id))
