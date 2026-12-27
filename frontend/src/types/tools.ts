/** The live channel messages and the tool runs they describe. */

export type ToolName =
  | 'ping'
  | 'traceroute'
  | 'pathping'
  | 'nslookup'
  | 'dns_lookup'
  | 'mac_lookup'
  | 'mx_lookup'
  | 'port_scan'
  | 'sntp_lookup'
  | 'ip_lookup'
  | 'domain_whois'
  | 'bgp_info'
  | 'whatismyip'
  | 'ip_blacklist'

export type DnsRecordType =
  'ALL' | 'A' | 'AAAA' | 'MX' | 'NS' | 'TXT' | 'CNAME' | 'SOA' | 'PTR' | 'SRV' | 'CAA'

export interface DnsRecord {
  readonly type: string
  readonly name: string
  readonly value: string
  readonly ttl: number
}

export interface NtpPoolOrganization {
  readonly id: string
  readonly label: string
  readonly description: string
  readonly servers: readonly string[]
}

export interface SntpPoolRow {
  readonly server: string
  readonly endpoint_ip?: string | null
  readonly network_time?: string | null
  readonly local_start_time?: string | null
  readonly local_end_time?: string | null
  readonly delay_ms?: number | null
  readonly offset_ms?: number | null
  readonly stratum?: number | null
  readonly reference?: string | null
  readonly duration_ms?: number | null
  readonly error?: string | null
}

export type BgpNodeRole = 'target' | 'upstream' | 'peer' | 'downstream'

export interface BgpGraphNode {
  readonly id: string
  readonly asn: string
  readonly label: string
  readonly description?: string | null
  readonly role: BgpNodeRole
  readonly power?: number
  readonly peers?: number
  readonly v4_peers?: number
  readonly v6_peers?: number
}

export interface BgpGraphEdge {
  readonly from: string
  readonly to: string
  readonly role: BgpNodeRole
  readonly power?: number
  readonly peers?: number
}

export interface BgpGraphData {
  readonly root_asn: string
  readonly root_label: string
  readonly af: string
  readonly nodes: readonly BgpGraphNode[]
  readonly edges: readonly BgpGraphEdge[]
  readonly summary: {
    readonly upstreams: number
    readonly peers: number
    readonly downstreams: number
    readonly shown_upstreams?: number
    readonly shown_peers?: number
    readonly shown_downstreams?: number
    readonly total: number
    readonly truncated: boolean
  }
}

export type BgpView =
  'info' | 'graph4' | 'graph6' | 'prefix4' | 'prefix6' | 'peer4' | 'peer6' | 'whois'

export type ToolEventName = 'started' | 'line' | 'hop' | 'result' | 'finished' | 'failed'

export interface MxRecord {
  readonly preference: number
  readonly exchange: string
  readonly ttl: number
}

export interface PortScanRow {
  readonly port: number
  readonly state: 'open' | 'closed' | 'filtered' | 'skipped'
  readonly rtt_ms?: number | null
  readonly detail?: string | null
}

export interface PublicIpRow {
  readonly family: 'IPv4' | 'IPv6'
  readonly address: string | null
  readonly status: 'available' | 'unavailable'
  readonly source: string
  readonly duration_ms: number
  readonly error?: string | null
}

export interface DnsblRow {
  readonly source: string
  readonly name: string
  readonly zone: string
  readonly documentation_url: string
  readonly address: string
  readonly listed: boolean | null
  readonly response_codes: readonly string[]
  readonly resolver: string | null
  readonly duration_ms: number
  readonly error?: string | null
  readonly status: 'listed' | 'clear' | 'unsupported' | 'unavailable'
}

export interface LookupSourceStatus {
  readonly source: string
  readonly ok: boolean
  readonly status: string
  readonly error?: string | null
  readonly duration_ms?: number
  readonly cached?: boolean
}

export interface ToolEvent {
  readonly type: 'tool'
  readonly run_id: string
  readonly tool: ToolName
  readonly event: ToolEventName
  readonly address?: string
  readonly sequence?: number
  readonly hop?: number
  readonly outcome?: string
  readonly rtt_ms?: number | null
  readonly error?: string | null
  readonly reached?: boolean
  readonly status?: number | null
  readonly status_text?: string | null
  readonly timeout_ms?: number
  readonly at?: string
  readonly count?: number
  readonly sent?: number
  readonly received?: number
  readonly loss_pct?: number
  readonly hops?: number
  readonly probes?: number
  readonly duration_ms?: number
  readonly query?: string
  readonly addresses?: readonly string[]
  readonly lookup_ms?: number
  readonly detail?: string
  readonly min_rtt_ms?: number | null
  readonly avg_rtt_ms?: number | null
  readonly max_rtt_ms?: number | null
  readonly jitter_ms?: number | null
  readonly started_at?: string
  readonly finished_at?: string
  readonly statuses?: readonly string[]
  readonly ok?: boolean
  readonly found?: number
  readonly resolver?: string
  readonly classification?: string
  readonly vendor?: string | null
  readonly prefix?: string | null
  readonly bits?: number | null
  readonly registry?: string | null
  readonly records?: readonly MxRecord[]
  readonly dns_records?: readonly DnsRecord[]
  readonly record_type?: string
  readonly resolvers_tried?: readonly string[]
  readonly fallback_used?: boolean
  readonly organization?: string
  readonly cached?: boolean
  readonly stratum?: number | null
  readonly reference?: string | null
  readonly offset_ms?: number | null
  readonly delay_ms?: number | null
  readonly server_time?: string
  readonly rows?: readonly (
    PortScanRow | SntpPoolRow | PublicIpRow | DnsblRow | Record<string, unknown>
  )[]
  readonly open?: number
  readonly closed?: number
  readonly filtered?: number
  readonly scanned?: number
  readonly scope?: string
  readonly country?: string | null
  readonly country_code?: string | null
  readonly continent?: string | null
  readonly region?: string | null
  readonly city?: string | null
  readonly postal?: string | null
  readonly coordinates?: string | null
  readonly timezone?: string | null
  readonly hostname?: string | null
  readonly anycast?: boolean | null
  readonly isp?: string | null
  readonly org?: string | null
  readonly asn?: string | null
  readonly as_domain?: string | null
  readonly handle?: string | null
  readonly cidr?: string | null
  readonly abuse_contact?: string | null
  readonly registration_date?: string | null
  readonly bootstrap?: string | null
  readonly attribution?: string | null
  readonly sources?: readonly LookupSourceStatus[]
  readonly domain?: string | null
  readonly registrar?: string | null
  readonly registrant?: string | null
  readonly creation_date?: string | null
  readonly expiration_date?: string | null
  readonly updated_date?: string | null
  readonly name_servers?: readonly string[]
  readonly source?: string | null
  readonly view?: BgpView
  readonly graph?: BgpGraphData | null
  readonly he_net_url?: string | null
  readonly note?: string | null
  readonly partial?: boolean
}

export interface LookupSourcePolicyState {
  readonly enabled: boolean
  readonly reason: string | null
  readonly token_configured?: boolean
}

export interface LookupStatusResponse {
  readonly external_lookups: boolean
  readonly sources: Readonly<Record<string, LookupSourcePolicyState>>
  readonly attribution: {
    readonly oui: string
    readonly geoip: string
    readonly ipinfo?: string
  }
  readonly sntp_pools?: readonly NtpPoolOrganization[]
  readonly dns_record_types?: readonly DnsRecordType[]
  readonly dns_resolvers?: {
    readonly primary: string
    readonly secondary: string
  }
}
