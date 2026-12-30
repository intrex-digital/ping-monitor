import { useEffect, useMemo, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Check, Copy, Download, History, Loader2, Search, Trash2 } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'

import { Badge, Button, Card, Input } from '@/components'
import { useLiveStatus } from '@/features/live/useLiveStatus'
import { useTargets } from '@/features/targets/useTargets'
import { PathJobSummary, ToolResults } from '@/features/tools/ToolResults'
import type { ToolPivotHandler } from '@/features/tools/ToolResults'
import { hopStatusLabel } from '@/features/tools/toolStatus'
import { ApiError } from '@/services/api'
import {
  fetchDiagnosticJob,
  fetchTraceRun,
  startMtr,
  startPmtud,
  startTcpTiming,
} from '@/services/diagnostics'
import {
  fetchLookupStatus,
  fetchToolRun,
  startBgpInfo,
  startDnsLookup,
  startDomainWhois,
  startIpLookup,
  startIpBlacklist,
  startMacLookup,
  startMxLookup,
  startNslookup,
  startPathping,
  startPing,
  startPortScan,
  startSntpLookup,
  startTraceroute,
  startWhatIsMyIp,
} from '@/services/tools'
import type {
  BgpView,
  DnsRecordType,
  LookupSourcePolicyState,
  NtpPoolOrganization,
  ToolEvent,
  ToolName,
} from '@/types/tools'
import { formatLatency } from '@/utils/format'
import type { ActiveToolId, ToolNavItem } from '@/features/tools/toolCatalog'
import { TOOL_GROUPS, TOOL_ITEMS, VALID_TOOL_IDS } from '@/features/tools/toolCatalog'

const DEFAULT_DNS_RECORD_TYPES: readonly DnsRecordType[] = [
  'ALL',
  'A',
  'AAAA',
  'MX',
  'NS',
  'TXT',
  'CNAME',
  'SOA',
  'PTR',
  'SRV',
  'CAA',
]

const DNS_RESOLVER_PRESETS: readonly { value: string; label: string }[] = [
  { value: '', label: 'Configured (Primary → Secondary)' },
  { value: 'system', label: 'System resolver' },
  { value: '1.1.1.1', label: 'Cloudflare (1.1.1.1)' },
  { value: '8.8.8.8', label: 'Google (8.8.8.8)' },
  { value: '9.9.9.9', label: 'Quad9 (9.9.9.9)' },
  { value: 'custom', label: 'Custom IP...' },
]

const DEFAULT_NTP_POOLS: readonly NtpPoolOrganization[] = [
  {
    id: 'pool.ntp.org',
    label: 'pool.ntp.org',
    description: 'NTP Pool Project global cluster',
    servers: ['0.pool.ntp.org', '1.pool.ntp.org', '2.pool.ntp.org', '3.pool.ntp.org'],
  },
  {
    id: 'google',
    label: 'Google Public NTP',
    description: 'Google smear-aware public time servers',
    servers: ['time1.google.com', 'time2.google.com', 'time3.google.com', 'time4.google.com'],
  },
  {
    id: 'cloudflare',
    label: 'Cloudflare Time',
    description: 'Cloudflare anycast NTP service',
    servers: ['time.cloudflare.com'],
  },
]

const BGP_VIEW_OPTIONS: readonly { value: BgpView; label: string }[] = [
  { value: 'info', label: 'ASN Info' },
  { value: 'graph4', label: 'Graph v4' },
  { value: 'graph6', label: 'Graph v6' },
  { value: 'prefix4', label: 'Prefix v4' },
  { value: 'prefix6', label: 'Prefix v6' },
  { value: 'peer4', label: 'Peer v4' },
  { value: 'peer6', label: 'Peer v6' },
  { value: 'whois', label: 'Whois' },
]

const PORT_PRESET_CHIPS = ['common', 'web', 'mail', '22,80,443'] as const

type Filter = 'all' | 'replies' | 'failures'
type MobileToolGroup = 'all' | (typeof TOOL_GROUPS)[number]

const FILTERS: readonly { value: Filter; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'replies', label: 'Replies' },
  { value: 'failures', label: 'Failures' },
]

const STREAM_FILTER_TOOLS = new Set<ToolName>(['ping', 'traceroute', 'pathping'])

interface RecentRun {
  readonly id: string
  readonly tool: ToolName
  readonly toolLabel: string
  readonly target: string
  readonly runId: string
}

const RECENT_RUNS_SESSION_KEY = 'pulsemonitor.tools.recentRuns.v1'
const MAX_RECENT_RUNS = 10

function isToolName(value: string): value is ToolName {
  return TOOL_ITEMS.some((item) => item.id === value && item.id !== 'path_diagnostics')
}

function isRecentRun(value: unknown): value is RecentRun {
  if (typeof value !== 'object' || value === null) return false
  if (
    !('id' in value) ||
    !('tool' in value) ||
    !('toolLabel' in value) ||
    !('target' in value) ||
    !('runId' in value)
  ) {
    return false
  }
  return (
    typeof value.id === 'string' &&
    typeof value.tool === 'string' &&
    isToolName(value.tool) &&
    typeof value.toolLabel === 'string' &&
    typeof value.target === 'string' &&
    typeof value.runId === 'string'
  )
}

function readRecentRuns(): readonly RecentRun[] {
  try {
    const stored = sessionStorage.getItem(RECENT_RUNS_SESSION_KEY)
    if (stored === null) return []
    const parsed: unknown = JSON.parse(stored)
    if (!Array.isArray(parsed)) {
      throw new TypeError('stored recent tool runs are not a list')
    }
    return parsed.filter(isRecentRun).slice(0, MAX_RECENT_RUNS)
  } catch (error) {
    console.warn('Could not restore recent tool runs from this browser session.', error)
    return []
  }
}

function eventSearchText(event: ToolEvent): string {
  return [
    event.tool,
    event.event,
    event.address,
    event.query,
    event.addresses?.join(' '),
    event.status_text,
    event.error,
    event.detail,
    event.outcome,
    event.vendor,
    event.classification,
    event.country,
    event.city,
    event.org,
    event.registrar,
    event.domain,
    event.asn,
    event.he_net_url,
    event.organization,
  ]
    .filter(Boolean)
    .join(' ')
    .toLowerCase()
}

function isReply(event: ToolEvent): boolean {
  if (event.event === 'result') return !event.error
  return event.outcome === 'reply' || event.outcome === 'hop'
}

function csvCell(value: unknown): string {
  const str = value === null || value === undefined ? '' : String(value)
  if (str.includes(',') || str.includes('"') || str.includes('\n')) {
    return `"${str.replaceAll('"', '""')}"`
  }
  return str
}

function extractExportRows(
  tool: ToolName,
  events: readonly ToolEvent[],
): Record<string, unknown>[] {
  if (tool === 'ping') {
    return events
      .filter((e) => e.event === 'line')
      .map((e) => ({
        sequence: e.sequence,
        outcome: e.outcome,
        address: e.address ?? '',
        rtt_ms: e.rtt_ms ?? '',
        status: e.status_text ?? '',
        time: e.at ?? '',
      }))
  }
  if (tool === 'traceroute' || tool === 'pathping') {
    return events
      .filter((e) => e.event === 'hop')
      .map((e) => ({
        hop: e.hop,
        address: e.address ?? '',
        outcome: e.outcome,
        rtt_ms: e.rtt_ms ?? e.avg_rtt_ms ?? '',
        loss_pct: e.loss_pct ?? '',
        status: e.status_text ?? '',
      }))
  }
  const res = events.find((e) => e.event === 'result')
  if (!res) return []
  if (tool === 'dns_lookup') return (res.dns_records ?? []).map((r) => ({ ...r }))
  if (tool === 'mx_lookup') return (res.records ?? []).map((r) => ({ ...r }))
  if (tool === 'sntp_lookup' && res.rows) return res.rows.map((r) => ({ ...r }))
  if (tool === 'port_scan' && res.rows) return res.rows.map((r) => ({ ...r }))
  if (tool === 'bgp_info' && res.rows) return res.rows.map((r) => ({ ...r }))
  if ((tool === 'whatismyip' || tool === 'ip_blacklist') && res.rows) {
    return res.rows.map((r) => ({ ...r }))
  }
  if (tool === 'nslookup') {
    return (res.addresses ?? []).map((address) => ({
      query: res.query ?? '',
      address,
      resolver: res.resolver ?? 'system DNS',
      lookup_ms: res.lookup_ms ?? '',
    }))
  }
  return [{ ...res }]
}

function SourceStatusBadge({ state }: { state: LookupSourcePolicyState | undefined }) {
  if (!state) return null
  return state.enabled ? <Badge tone="up">Enabled</Badge> : <Badge tone="warning">Disabled</Badge>
}

export function ToolsPage() {
  const { toolEvents, isConnected } = useLiveStatus()
  const [searchParams, setSearchParams] = useSearchParams()
  const [recentRuns, setRecentRuns] = useState<readonly RecentRun[]>(readRecentRuns)
  const [runsByTool, setRunsByTool] = useState<Partial<Record<ToolName, string>>>(() => {
    const restored: Partial<Record<ToolName, string>> = {}
    for (const run of [...recentRuns].reverse()) restored[run.tool] = run.runId
    return restored
  })
  const recentRunsRef = useRef(recentRuns)

  const rawTool = searchParams.get('tool') as ActiveToolId | null
  const activeId: ActiveToolId =
    rawTool && VALID_TOOL_IDS.has(rawTool) ? rawTool : (recentRuns[0]?.tool ?? 'ping')
  const targetParam = searchParams.get('target')?.trim() ?? ''
  const portsParam = searchParams.get('ports')?.trim() ?? ''

  function selectTool(id: ActiveToolId) {
    setSearchParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        next.set('tool', id)
        return next
      },
      { replace: true },
    )
    setSearch('')
    setFilter('all')
  }

  const [toolFilter, setToolFilter] = useState('')
  const [mobileToolGroup, setMobileToolGroup] = useState<MobileToolGroup>('all')
  const [recentRunHistoryError, setRecentRunHistoryError] = useState<string | null>(null)
  const [copiedJson, setCopiedJson] = useState(false)

  const updateRecentRuns = (update: (previous: readonly RecentRun[]) => readonly RecentRun[]) => {
    const next = update(recentRunsRef.current)
    recentRunsRef.current = next
    setRecentRuns(next)
    try {
      sessionStorage.setItem(RECENT_RUNS_SESSION_KEY, JSON.stringify(next))
      setRecentRunHistoryError(null)
    } catch (error) {
      console.error('Could not save recent tool runs in this browser session.', error)
      setRecentRunHistoryError('Recent runs could not be saved in this browser session.')
    }
  }

  useEffect(() => {
    if (!copiedJson) return
    const timer = setTimeout(() => setCopiedJson(false), 2000)
    return () => clearTimeout(timer)
  }, [copiedJson])

  const recordRun = (tool: ToolName, target: string, runId: string) => {
    setRunsByTool((prev) => ({ ...prev, [tool]: runId }))
    const label = TOOL_ITEMS.find((item) => item.id === tool)?.label ?? tool
    updateRecentRuns((prev) =>
      [
        { id: runId, tool, toolLabel: label, target, runId },
        ...prev.filter((item) => !(item.tool === tool && item.target === target)).slice(0, 5),
      ].slice(0, MAX_RECENT_RUNS),
    )
  }

  const clearCurrentResult = (tool: ToolName) => {
    const runId = runsByTool[tool]
    setRunsByTool((prev) => {
      const next = { ...prev }
      delete next[tool]
      return next
    })
    if (runId) updateRecentRuns((prev) => prev.filter((run) => run.runId !== runId))
  }

  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState<Filter>('all')

  // Connectivity tools state
  const [address, setAddress] = useState(targetParam)
  const [count, setCount] = useState('4')
  const [connStarting, setConnStarting] = useState(false)
  const [connError, setConnError] = useState<string | null>(null)

  // Path diagnostics state
  const [pathTargetId, setPathTargetId] = useState<number | ''>('')
  const [pathJobId, setPathJobId] = useState<number | null>(null)
  const [pathError, setPathError] = useState<string | null>(null)
  const [pathStarting, setPathStarting] = useState(false)
  const [pathTcpPort, setPathTcpPort] = useState('443')

  // DNS Lookup state
  const [dnsQuery, setDnsQuery] = useState(targetParam)
  const [dnsRecordType, setDnsRecordType] = useState<DnsRecordType>('ALL')
  const [dnsResolverChoice, setDnsResolverChoice] = useState('')
  const [dnsCustomResolver, setDnsCustomResolver] = useState('')
  const [dnsStarting, setDnsStarting] = useState(false)
  const [dnsError, setDnsError] = useState<string | null>(null)

  // MX Lookup state
  const [mxDomain, setMxDomain] = useState(targetParam)
  const [mxStarting, setMxStarting] = useState(false)
  const [mxError, setMxError] = useState<string | null>(null)

  // MAC Lookup state
  const [macAddress, setMacAddress] = useState('')
  const [macStarting, setMacStarting] = useState(false)
  const [macError, setMacError] = useState<string | null>(null)

  // SNTP state
  const [sntpOrg, setSntpOrg] = useState('pool.ntp.org')
  const [sntpStarting, setSntpStarting] = useState(false)
  const [sntpError, setSntpError] = useState<string | null>(null)

  // Port scan state
  const [portTarget, setPortTarget] = useState(targetParam || '127.0.0.1')
  const [portList, setPortList] = useState(portsParam || 'common')
  const [portStarting, setPortStarting] = useState(false)
  const [portError, setPortError] = useState<string | null>(null)

  // IP Lookup state
  const [ipAddress, setIpAddress] = useState(targetParam)
  const [ipStarting, setIpStarting] = useState(false)
  const [ipError, setIpError] = useState<string | null>(null)

  // Server egress and DNS blocklist state
  const [ipBlacklistAddress, setIpBlacklistAddress] = useState(targetParam)
  const [ipBlacklistStarting, setIpBlacklistStarting] = useState(false)
  const [ipBlacklistError, setIpBlacklistError] = useState<string | null>(null)
  const [whatIsMyIpStarting, setWhatIsMyIpStarting] = useState(false)
  const [whatIsMyIpError, setWhatIsMyIpError] = useState<string | null>(null)

  // Domain Whois state
  const [whoisDomain, setWhoisDomain] = useState(targetParam)
  const [whoisStarting, setWhoisStarting] = useState(false)
  const [whoisError, setWhoisError] = useState<string | null>(null)

  // BGP state
  const [bgpAsn, setBgpAsn] = useState('AS15169')
  const [bgpView, setBgpView] = useState<BgpView>('graph4')
  const [bgpStarting, setBgpStarting] = useState(false)
  const [bgpError, setBgpError] = useState<string | null>(null)

  const targets = useTargets()
  const lookupStatus = useQuery({
    queryKey: ['tools-lookup-status'],
    queryFn: fetchLookupStatus,
  })
  const pathJob = useQuery({
    queryKey: ['diagnostic-job', pathJobId],
    queryFn: () => fetchDiagnosticJob(pathJobId as number),
    enabled: pathJobId !== null,
    refetchInterval: (query) => {
      const status = query.state.data?.status
      return status === 'queued' || status === 'running' ? 1000 : false
    },
  })
  const pathTraceId =
    typeof pathJob.data?.output_summary?.run_id === 'number'
      ? pathJob.data.output_summary.run_id
      : null
  const pathTrace = useQuery({
    queryKey: ['diagnostic-trace', pathTargetId, pathTraceId],
    queryFn: () => fetchTraceRun(pathTargetId as number, pathTraceId as number),
    enabled: pathTargetId !== '' && pathTraceId !== null,
  })

  const sources = lookupStatus.data?.sources
  const ntpPools = lookupStatus.data?.sntp_pools ?? DEFAULT_NTP_POOLS
  const dnsRecordTypes = lookupStatus.data?.dns_record_types ?? DEFAULT_DNS_RECORD_TYPES
  const activeNav: ToolNavItem = TOOL_ITEMS.find((item) => item.id === activeId) ?? TOOL_ITEMS[0]!

  const filteredToolItems = useMemo(() => {
    const q = toolFilter.trim().toLowerCase()
    if (!q) return TOOL_ITEMS
    return TOOL_ITEMS.filter(
      (item) =>
        item.label.toLowerCase().includes(q) ||
        item.group.toLowerCase().includes(q) ||
        item.description.toLowerCase().includes(q),
    )
  }, [toolFilter])
  const mobileToolItems = useMemo(
    () =>
      filteredToolItems.filter(
        (item) => mobileToolGroup === 'all' || item.group === mobileToolGroup,
      ),
    [filteredToolItems, mobileToolGroup],
  )

  const currentRunId = activeId === 'path_diagnostics' ? null : (runsByTool[activeId] ?? null)
  const toolRun = useQuery({
    queryKey: ['tool-run', currentRunId],
    queryFn: () => {
      if (currentRunId === null) throw new Error('No tool run is selected')
      return fetchToolRun(currentRunId)
    },
    enabled: currentRunId !== null,
    refetchInterval: (query) => (query.state.data?.status === 'running' ? 1000 : false),
    retry: (failureCount, error) =>
      !(error instanceof ApiError && error.status === 404) && failureCount < 2,
  })

  const isToolRunning = (toolId: ActiveToolId): boolean => {
    if (toolId === 'path_diagnostics') {
      const st = pathJob.data?.status
      return st === 'queued' || st === 'running'
    }
    const id = runsByTool[toolId]
    if (!id) return false
    if (toolRun.data?.run_id === id) return toolRun.data.status === 'running'
    const events = toolEvents.filter((event) => event.run_id === id)
    if (events.length === 0) return false
    return !events.some((event) => event.event === 'finished' || event.event === 'failed')
  }

  const runEvents = useMemo(() => {
    if (currentRunId === null) return []
    const merged = [
      ...(toolRun.data?.events ?? []),
      ...toolEvents.filter((event) => event.run_id === currentRunId),
    ]
    const seen = new Set<string>()
    return merged.filter((event) => {
      const key = JSON.stringify(event)
      if (seen.has(key)) return false
      seen.add(key)
      return true
    })
  }, [toolEvents, currentRunId, toolRun.data])
  const finished = useMemo(
    () => [...runEvents].reverse().find((event) => event.event === 'finished'),
    [runEvents],
  )
  const failedEvents = useMemo(
    () => runEvents.filter((event) => event.event === 'failed'),
    [runEvents],
  )
  const activeIsStreaming =
    currentRunId !== null &&
    !toolRun.isError &&
    finished === undefined &&
    failedEvents.length === 0 &&
    toolRun.data?.status !== 'finished' &&
    toolRun.data?.status !== 'failed'
  const toolRunNotFound = toolRun.error instanceof ApiError && toolRun.error.status === 404
  const toolRunErrorMessage = toolRun.isError
    ? toolRunNotFound
      ? 'This tool run is no longer available on the server. Start a new run.'
      : toolRun.error instanceof ApiError
        ? `Could not recover this tool run: ${toolRun.error.message}`
        : 'Could not recover this tool run. Check the connection and retry.'
    : null

  const lookupResult = useMemo(
    () => runEvents.find((event) => event.tool === 'nslookup' && event.event === 'result'),
    [runEvents],
  )
  const dnsResult = useMemo(
    () => runEvents.find((event) => event.tool === 'dns_lookup' && event.event === 'result'),
    [runEvents],
  )
  const macResult = useMemo(
    () => runEvents.find((event) => event.tool === 'mac_lookup' && event.event === 'result'),
    [runEvents],
  )
  const mxResult = useMemo(
    () => runEvents.find((event) => event.tool === 'mx_lookup' && event.event === 'result'),
    [runEvents],
  )
  const sntpResult = useMemo(
    () => runEvents.find((event) => event.tool === 'sntp_lookup' && event.event === 'result'),
    [runEvents],
  )
  const portResult = useMemo(
    () => runEvents.find((event) => event.tool === 'port_scan' && event.event === 'result'),
    [runEvents],
  )
  const ipResult = useMemo(
    () => runEvents.find((event) => event.tool === 'ip_lookup' && event.event === 'result'),
    [runEvents],
  )
  const whatIsMyIpResult = useMemo(
    () => runEvents.find((event) => event.tool === 'whatismyip' && event.event === 'result'),
    [runEvents],
  )
  const ipBlacklistResult = useMemo(
    () => runEvents.find((event) => event.tool === 'ip_blacklist' && event.event === 'result'),
    [runEvents],
  )
  const whoisResult = useMemo(
    () => runEvents.find((event) => event.tool === 'domain_whois' && event.event === 'result'),
    [runEvents],
  )
  const bgpResult = useMemo(
    () => runEvents.find((event) => event.tool === 'bgp_info' && event.event === 'result'),
    [runEvents],
  )

  const visibleEvents = useMemo(() => {
    const term = search.trim().toLowerCase()
    return runEvents.filter((event) => {
      if (filter === 'replies' && event.event !== 'finished' && !isReply(event)) return false
      if (filter === 'failures' && event.event !== 'finished' && isReply(event)) return false
      return term === '' || eventSearchText(event).includes(term)
    })
  }, [runEvents, search, filter])

  const selectedPoolOrg = useMemo(
    () => ntpPools.find((org) => org.id === sntpOrg) ?? null,
    [ntpPools, sntpOrg],
  )

  const activeSourceState =
    activeId === 'sntp_lookup'
      ? sntpOrg === 'configured'
        ? sources?.sntp_lookup
        : sources?.sntp_pool
      : activeNav.statusKey
        ? sources?.[activeNav.statusKey]
        : undefined

  async function runConnectivity(
    kind: 'ping' | 'traceroute' | 'pathping' | 'nslookup',
    overrideTarget?: string,
  ) {
    setConnError(null)
    setConnStarting(true)
    try {
      const target = (overrideTarget ?? address).trim()
      if (!target) return
      if (overrideTarget) setAddress(target)
      const started =
        kind === 'ping'
          ? await startPing(target, Number(count))
          : kind === 'traceroute'
            ? await startTraceroute(target)
            : kind === 'pathping'
              ? await startPathping(target)
              : await startNslookup(target)
      recordRun(kind, target, started.run_id)
    } catch (caught) {
      setConnError(caught instanceof ApiError ? caught.message : 'Could not start the tool.')
    } finally {
      setConnStarting(false)
    }
  }

  async function runPath(kind: 'mtr' | 'pmtud' | 'tcp') {
    if (pathTargetId === '') {
      setPathError('Choose a target.')
      return
    }
    setPathError(null)
    setPathStarting(true)
    try {
      const started =
        kind === 'mtr'
          ? await startMtr(pathTargetId)
          : kind === 'pmtud'
            ? await startPmtud(pathTargetId)
            : await startTcpTiming(pathTargetId, Number(pathTcpPort))
      setPathJobId(started.job_id)
    } catch (caught) {
      setPathError(caught instanceof ApiError ? caught.message : 'Could not start the diagnostic.')
    } finally {
      setPathStarting(false)
    }
  }

  async function runDns(overrideQuery?: string, overrideType?: DnsRecordType) {
    const query = (overrideQuery ?? dnsQuery).trim()
    const rtype = overrideType ?? dnsRecordType
    if (!query) return
    if (overrideQuery) setDnsQuery(query)
    if (overrideType) setDnsRecordType(overrideType)
    setDnsError(null)
    setDnsStarting(true)
    const resolver =
      dnsResolverChoice === 'custom'
        ? dnsCustomResolver.trim()
        : dnsResolverChoice.trim() || undefined
    try {
      const started = await startDnsLookup(query, rtype, resolver)
      recordRun('dns_lookup', `${query} (${rtype})`, started.run_id)
    } catch (caught) {
      setDnsError(caught instanceof ApiError ? caught.message : 'Could not start the DNS lookup.')
    } finally {
      setDnsStarting(false)
    }
  }

  async function runMx(overrideDomain?: string) {
    const domain = (overrideDomain ?? mxDomain).trim()
    if (!domain) return
    if (overrideDomain) setMxDomain(domain)
    setMxError(null)
    setMxStarting(true)
    try {
      const started = await startMxLookup(domain)
      recordRun('mx_lookup', domain, started.run_id)
    } catch (caught) {
      setMxError(caught instanceof ApiError ? caught.message : 'Could not look up the MX records.')
    } finally {
      setMxStarting(false)
    }
  }

  async function runMac(overrideMac?: string) {
    const mac = (overrideMac ?? macAddress).trim()
    if (!mac) return
    if (overrideMac) setMacAddress(mac)
    setMacError(null)
    setMacStarting(true)
    try {
      const started = await startMacLookup(mac)
      recordRun('mac_lookup', mac, started.run_id)
    } catch (caught) {
      setMacError(
        caught instanceof ApiError ? caught.message : 'Could not look up the MAC address.',
      )
    } finally {
      setMacStarting(false)
    }
  }

  async function runSntp(event?: FormEvent<HTMLFormElement>, overrideOrg?: string) {
    event?.preventDefault()
    const chosenOrg = overrideOrg ?? sntpOrg
    if (overrideOrg) setSntpOrg(overrideOrg)
    setSntpError(null)
    setSntpStarting(true)
    try {
      const started = await startSntpLookup(chosenOrg === 'configured' ? undefined : chosenOrg)
      recordRun('sntp_lookup', chosenOrg, started.run_id)
    } catch (caught) {
      setSntpError(caught instanceof ApiError ? caught.message : 'Could not check the time.')
    } finally {
      setSntpStarting(false)
    }
  }

  async function runPortScan(overrideTarget?: string, overridePorts?: string) {
    const target = (overrideTarget ?? portTarget).trim()
    const ports = (overridePorts ?? portList).trim()
    if (!target) return
    if (overrideTarget) setPortTarget(target)
    if (overridePorts) setPortList(overridePorts)
    setPortError(null)
    setPortStarting(true)
    try {
      const started = await startPortScan(target, ports || undefined)
      recordRun('port_scan', `${target} (${ports || 'common'})`, started.run_id)
    } catch (caught) {
      setPortError(caught instanceof ApiError ? caught.message : 'Could not start the port scan.')
    } finally {
      setPortStarting(false)
    }
  }

  async function runIpLookup(overrideTarget?: string) {
    const target = (overrideTarget ?? ipAddress).trim()
    if (!target) return
    if (overrideTarget) setIpAddress(target)
    setIpError(null)
    setIpStarting(true)
    try {
      const started = await startIpLookup(target)
      recordRun('ip_lookup', target, started.run_id)
    } catch (caught) {
      setIpError(caught instanceof ApiError ? caught.message : 'Could not start the IP lookup.')
    } finally {
      setIpStarting(false)
    }
  }

  async function runWhatIsMyIp() {
    setWhatIsMyIpError(null)
    setWhatIsMyIpStarting(true)
    try {
      const started = await startWhatIsMyIp()
      recordRun('whatismyip', 'PulseMonitor server egress', started.run_id)
    } catch (caught) {
      setWhatIsMyIpError(
        caught instanceof ApiError ? caught.message : 'Could not detect the server IP address.',
      )
    } finally {
      setWhatIsMyIpStarting(false)
    }
  }

  async function runIpBlacklist(overrideAddress?: string) {
    const target = (overrideAddress ?? ipBlacklistAddress).trim()
    if (!target) return
    if (overrideAddress) setIpBlacklistAddress(target)
    setIpBlacklistError(null)
    setIpBlacklistStarting(true)
    try {
      const started = await startIpBlacklist(target)
      recordRun('ip_blacklist', target, started.run_id)
    } catch (caught) {
      setIpBlacklistError(
        caught instanceof ApiError ? caught.message : 'Could not check the IP blocklists.',
      )
    } finally {
      setIpBlacklistStarting(false)
    }
  }

  async function runWhois(overrideDomain?: string) {
    const domain = (overrideDomain ?? whoisDomain).trim()
    if (!domain) return
    if (overrideDomain) setWhoisDomain(domain)
    setWhoisError(null)
    setWhoisStarting(true)
    try {
      const started = await startDomainWhois(domain)
      recordRun('domain_whois', domain, started.run_id)
    } catch (caught) {
      setWhoisError(
        caught instanceof ApiError ? caught.message : 'Could not start the domain WHOIS lookup.',
      )
    } finally {
      setWhoisStarting(false)
    }
  }

  async function runBgpInfo(viewOverride?: BgpView, asnOverride?: string) {
    const activeView = viewOverride ?? bgpView
    const targetAsn = (asnOverride ?? bgpAsn).trim()
    if (!targetAsn) return
    setBgpError(null)
    setBgpStarting(true)
    if (viewOverride) setBgpView(viewOverride)
    if (asnOverride) setBgpAsn(asnOverride)
    try {
      const started = await startBgpInfo(targetAsn, activeView)
      recordRun('bgp_info', `${targetAsn} (${activeView})`, started.run_id)
    } catch (caught) {
      setBgpError(caught instanceof ApiError ? caught.message : 'Could not start the BGP lookup.')
    } finally {
      setBgpStarting(false)
    }
  }

  const handlePivot: ToolPivotHandler = (tool, value, extra) => {
    const cleaned = value.trim()
    if (!cleaned) return
    selectTool(tool)
    if (tool === 'ping' || tool === 'traceroute' || tool === 'pathping' || tool === 'nslookup') {
      void runConnectivity(tool, cleaned)
    } else if (tool === 'ip_lookup') {
      void runIpLookup(cleaned)
    } else if (tool === 'ip_blacklist') {
      void runIpBlacklist(cleaned)
    } else if (tool === 'dns_lookup') {
      const rtype = (extra?.recordType as DnsRecordType | undefined) ?? 'ALL'
      void runDns(cleaned, rtype)
    } else if (tool === 'mx_lookup') {
      void runMx(cleaned)
    } else if (tool === 'domain_whois') {
      void runWhois(cleaned)
    } else if (tool === 'bgp_info') {
      const view = (extra?.bgpView as BgpView | undefined) ?? 'graph4'
      void runBgpInfo(view, cleaned)
    }
  }

  const applyExample = (example: string) => {
    if (
      activeId === 'ping' ||
      activeId === 'traceroute' ||
      activeId === 'pathping' ||
      activeId === 'nslookup'
    ) {
      setAddress(example)
    } else if (activeId === 'dns_lookup') {
      setDnsQuery(example)
    } else if (activeId === 'mx_lookup') {
      setMxDomain(example)
    } else if (activeId === 'ip_lookup') {
      setIpAddress(example)
    } else if (activeId === 'ip_blacklist') {
      setIpBlacklistAddress(example)
    } else if (activeId === 'domain_whois') {
      setWhoisDomain(example)
    } else if (activeId === 'bgp_info') {
      setBgpAsn(example)
    } else if (activeId === 'mac_lookup') {
      setMacAddress(example)
    } else if (activeId === 'port_scan') {
      setPortTarget(example)
    }
  }

  const handleCopyJson = async () => {
    if (runEvents.length === 0) return
    try {
      await navigator.clipboard.writeText(JSON.stringify(runEvents, null, 2))
      setCopiedJson(true)
    } catch {
      setCopiedJson(false)
    }
  }

  const handleExportCsv = () => {
    if (activeId === 'path_diagnostics' || runEvents.length === 0) return
    const rows = extractExportRows(activeId, runEvents)
    if (rows.length === 0) return
    const firstRow = rows[0] ?? {}
    const columns = Object.keys(firstRow)
    const lines = [
      columns.map(csvCell).join(','),
      ...rows.map((row) => columns.map((col) => csvCell(row[col])).join(',')),
    ]
    const blob = new Blob([lines.join('\r\n')], { type: 'text/csv;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = `${activeId}-results.csv`
    anchor.click()
    URL.revokeObjectURL(url)
  }

  const configuredPrimary = lookupStatus.data?.dns_resolvers?.primary ?? ''
  const configuredSecondary = lookupStatus.data?.dns_resolvers?.secondary ?? ''
  const ActiveIcon = activeNav.icon

  return (
    <div className="flex w-full flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-page-title text-ink">Network tools</h1>
          <p className="text-body text-muted">
            Interactive diagnostics workspace with live streaming, quick pivots, and per-tool
            results.
          </p>
          <Link
            to="/network-utilities"
            className="mt-1 inline-flex text-label text-primary underline hover:no-underline"
          >
            Open network utilities
          </Link>
        </div>

        {lookupStatus.data ? (
          <div className="flex flex-wrap items-center gap-2 rounded-control border border-border bg-surface px-3 py-1.5 text-label">
            <span className="font-medium text-ink">External lookups:</span>
            {lookupStatus.data.external_lookups ? (
              <Badge tone="up">Enabled</Badge>
            ) : (
              <>
                <Badge tone="warning">Disabled</Badge>
                <Link to="/settings" className="text-primary underline hover:no-underline">
                  Enable in Settings
                </Link>
              </>
            )}
          </div>
        ) : null}
      </div>

      {/* Recent runs quick-jump strip */}
      {recentRuns.length > 0 ? (
        <div className="flex flex-wrap items-center gap-1.5 rounded-control border border-border bg-surface px-3 py-2 text-label">
          <span className="mr-1 inline-flex items-center gap-1 font-medium text-muted">
            <History aria-hidden="true" className="size-3.5" />
            Recent:
          </span>
          {recentRuns.map((entry) => {
            const active = runsByTool[entry.tool] === entry.runId && activeId === entry.tool
            return (
              <button
                key={entry.id}
                type="button"
                onClick={() => {
                  selectTool(entry.tool)
                  setRunsByTool((prev) => ({ ...prev, [entry.tool]: entry.runId }))
                }}
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 transition-colors ${
                  active
                    ? 'border-primary bg-background font-medium text-primary'
                    : 'border-border bg-background/50 text-ink hover:border-primary/50 hover:bg-background'
                }`}
              >
                <span className="text-muted">{entry.toolLabel}:</span>
                <span className="font-mono">{entry.target}</span>
              </button>
            )
          })}
        </div>
      ) : null}
      {recentRunHistoryError ? (
        <p role="status" className="text-label text-status-warning">
          {recentRunHistoryError}
        </p>
      ) : null}

      {/* Mobile tool navigation keeps the same search and categories as the desktop sidebar. */}
      <div className="flex flex-col gap-2 lg:hidden">
        <div className="grid gap-2 sm:grid-cols-[minmax(0,1fr)_auto]">
          <label className="relative flex items-center">
            <Search
              aria-hidden="true"
              className="pointer-events-none absolute left-2.5 size-3.5 text-muted"
            />
            <input
              type="search"
              aria-label="Search network tools"
              placeholder="Search tools..."
              value={toolFilter}
              onChange={(event) => setToolFilter(event.target.value)}
              className="h-9 w-full rounded-control border border-control-border bg-surface pl-8 pr-2.5 text-label text-ink placeholder:text-muted"
            />
          </label>
          <select
            aria-label="Mobile tool category"
            value={mobileToolGroup}
            onChange={(event) => {
              const group = event.target.value as MobileToolGroup
              setMobileToolGroup(group)
              setToolFilter('')
              if (group !== 'all') {
                const firstToolInGroup = TOOL_ITEMS.find((item) => item.group === group)
                if (firstToolInGroup) selectTool(firstToolInGroup.id)
              }
            }}
            className="h-9 rounded-control border border-control-border bg-surface px-3 text-label text-ink"
          >
            <option value="all">All categories</option>
            {TOOL_GROUPS.map((group) => (
              <option key={group} value={group}>
                {group}
              </option>
            ))}
          </select>
        </div>
        <div
          role="group"
          aria-label="Mobile network tools"
          className="flex gap-1.5 overflow-x-auto rounded-card border border-border bg-surface p-1.5"
        >
          {mobileToolItems.map((item) => {
            const Icon = item.icon
            const selected = activeId === item.id
            const running = isToolRunning(item.id)
            const hasResult = item.id !== 'path_diagnostics' && Boolean(runsByTool[item.id])
            return (
              <button
                key={item.id}
                type="button"
                aria-pressed={selected}
                onClick={() => selectTool(item.id)}
                className={`inline-flex shrink-0 items-center gap-1.5 rounded-control px-3 py-1.5 text-label transition-colors ${
                  selected
                    ? 'bg-primary font-medium text-on-primary'
                    : 'text-ink hover:bg-background'
                }`}
              >
                {running ? (
                  <Loader2 aria-hidden="true" className="size-3.5 animate-spin" />
                ) : (
                  <Icon aria-hidden="true" className="size-3.5" />
                )}
                {item.label}
                {hasResult && !selected && !running ? (
                  <span className="size-1.5 rounded-full bg-primary" aria-label="has results" />
                ) : null}
              </button>
            )
          })}
          {mobileToolItems.length === 0 ? (
            <p className="px-2 py-2 text-label text-muted">
              No tools match &ldquo;{toolFilter}&rdquo;.
            </p>
          ) : null}
        </div>
      </div>

      <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-[252px_minmax(0,1fr)]">
        {/* Desktop sidebar tool switcher */}
        <aside className="hidden lg:sticky lg:top-4 lg:block">
          <Card className="flex flex-col gap-3 p-2.5">
            <label className="relative flex items-center">
              <Search
                aria-hidden="true"
                className="pointer-events-none absolute left-2.5 size-3.5 text-muted"
              />
              <input
                type="search"
                aria-label="Filter tools"
                placeholder="Filter tools..."
                value={toolFilter}
                onChange={(event) => setToolFilter(event.target.value)}
                className="h-8 w-full rounded-control border border-control-border bg-background/60 pl-8 pr-2.5 text-label text-ink placeholder:text-muted"
              />
            </label>

            {TOOL_GROUPS.map((group) => {
              const items = filteredToolItems.filter((item) => item.group === group)
              if (items.length === 0) return null
              return (
                <div key={group} className="flex flex-col gap-0.5">
                  <p className="px-2.5 pb-1 pt-1 text-[11px] font-semibold uppercase tracking-wide text-muted">
                    {group}
                  </p>
                  {items.map((item) => {
                    const Icon = item.icon
                    const selected = activeId === item.id
                    const running = isToolRunning(item.id)
                    const hasResult = item.id !== 'path_diagnostics' && Boolean(runsByTool[item.id])
                    const sourceState =
                      item.id === 'sntp_lookup'
                        ? (sources?.sntp_pool ?? sources?.sntp_lookup)
                        : item.statusKey
                          ? sources?.[item.statusKey]
                          : undefined
                    return (
                      <button
                        key={item.id}
                        type="button"
                        aria-current={selected ? 'true' : undefined}
                        onClick={() => selectTool(item.id)}
                        className={`flex w-full items-center justify-between gap-2 rounded-control px-2.5 py-2 text-left text-body transition-all ${
                          selected
                            ? 'border-l-2 border-primary bg-background font-medium text-primary'
                            : 'text-ink hover:bg-background/70'
                        }`}
                      >
                        <span className="flex min-w-0 items-center gap-2">
                          {running ? (
                            <Loader2
                              aria-hidden="true"
                              className="size-4 shrink-0 animate-spin text-primary"
                            />
                          ) : (
                            <Icon
                              aria-hidden="true"
                              className={`size-4 shrink-0 ${selected ? 'text-primary' : 'text-accent'}`}
                            />
                          )}
                          <span className="truncate">{item.label}</span>
                        </span>
                        <span className="flex shrink-0 items-center gap-1.5">
                          {hasResult && !running ? (
                            <span
                              className="size-1.5 rounded-full bg-status-up"
                              title="Results available"
                            />
                          ) : null}
                          {sourceState && !sourceState.enabled ? (
                            <span
                              className="size-2 rounded-full bg-status-warning"
                              title={sourceState.reason ?? 'Disabled'}
                            />
                          ) : null}
                        </span>
                      </button>
                    )
                  })}
                </div>
              )
            })}

            {filteredToolItems.length === 0 ? (
              <p className="px-2 py-3 text-center text-label text-muted">
                No tools match &ldquo;{toolFilter}&rdquo;.
              </p>
            ) : null}
          </Card>
        </aside>

        {/* Active Tool Workspace */}
        <section className="flex min-w-0 flex-col gap-4">
          <Card className="flex flex-col gap-4">
            <div className="flex flex-wrap items-start justify-between gap-2 border-b border-border pb-3">
              <div>
                <h2 className="flex items-center gap-2 text-section-title text-ink">
                  <ActiveIcon aria-hidden="true" className="size-5 text-accent" />
                  {activeNav.label}
                  {activeIsStreaming ? (
                    <Badge tone="warning">
                      <span className="inline-flex items-center gap-1">
                        <Loader2 aria-hidden="true" className="size-3 animate-spin" />
                        Running
                      </span>
                    </Badge>
                  ) : null}
                </h2>
                <p className="mt-0.5 text-label text-muted">{activeNav.description}</p>
              </div>
              <div className="flex items-center gap-2">
                {activeSourceState ? <SourceStatusBadge state={activeSourceState} /> : null}
                {currentRunId !== null && !isConnected ? (
                  <Badge tone="warning">Reconnecting…</Badge>
                ) : null}
              </div>
            </div>

            {activeIsStreaming ? (
              <div className="h-1 w-full overflow-hidden rounded-full bg-border">
                <div className="h-full w-1/2 animate-pulse rounded-full bg-primary" />
              </div>
            ) : null}

            {activeSourceState && !activeSourceState.enabled && activeSourceState.reason ? (
              <p className="rounded-control border border-border bg-status-warning-bg px-3 py-2 text-label text-status-warning">
                {activeSourceState.reason}{' '}
                <Link to="/settings" className="font-semibold underline hover:no-underline">
                  Open Settings
                </Link>
              </p>
            ) : null}

            {/* ---- Ping / Traceroute / Pathping / NSLookup ---- */}
            {activeId === 'ping' ||
            activeId === 'traceroute' ||
            activeId === 'pathping' ||
            activeId === 'nslookup' ? (
              <form
                className="flex flex-wrap items-end gap-3"
                onSubmit={(event) => {
                  event.preventDefault()
                  void runConnectivity(activeId)
                }}
              >
                <div className="min-w-60 max-w-sm flex-1">
                  <Input
                    label="Address"
                    value={address}
                    placeholder="10.0.0.1 or example.com"
                    onChange={(event) => setAddress(event.target.value)}
                  />
                </div>
                {activeId === 'ping' ? (
                  <div className="w-28">
                    <Input
                      label="Packets"
                      type="number"
                      min={1}
                      max={20}
                      value={count}
                      onChange={(event) => setCount(event.target.value)}
                    />
                  </div>
                ) : null}
                <Button
                  type="submit"
                  isLoading={connStarting}
                  disabled={address.trim() === '' || connStarting}
                >
                  {activeId === 'ping'
                    ? 'Run ping'
                    : activeId === 'traceroute'
                      ? 'Run traceroute'
                      : activeId === 'pathping'
                        ? 'Run pathping'
                        : 'Run NSLookup'}
                </Button>
                {connError ? (
                  <p role="alert" className="w-full text-label text-status-down">
                    {connError}
                  </p>
                ) : null}
              </form>
            ) : null}

            {/* ---- Server public egress ---- */}
            {activeId === 'whatismyip' ? (
              <div className="flex flex-col items-start gap-3">
                <p className="max-w-3xl text-body text-muted">
                  Detects the public IPv4 and IPv6 addresses used by the PulseMonitor server for
                  outbound connections. This does not report the address of your browser.
                </p>
                <Button
                  type="button"
                  isLoading={whatIsMyIpStarting}
                  disabled={whatIsMyIpStarting}
                  onClick={() => void runWhatIsMyIp()}
                >
                  Detect server IP
                </Button>
                {whatIsMyIpError ? (
                  <p role="alert" className="text-label text-status-down">
                    {whatIsMyIpError}
                  </p>
                ) : null}
              </div>
            ) : null}

            {/* ---- DNS Lookup ---- */}
            {activeId === 'dns_lookup' ? (
              <form
                className="flex flex-col gap-3"
                onSubmit={(event) => {
                  event.preventDefault()
                  void runDns()
                }}
              >
                <div className="flex flex-wrap items-end gap-3">
                  <div className="min-w-56 max-w-sm flex-1">
                    <Input
                      label={dnsRecordType === 'PTR' ? 'IP address or reverse zone' : 'Domain name'}
                      value={dnsQuery}
                      placeholder={dnsRecordType === 'PTR' ? '8.8.8.8' : 'example.com'}
                      onChange={(event) => setDnsQuery(event.target.value)}
                    />
                  </div>
                  <label className="flex flex-col gap-1 text-label font-medium text-ink">
                    Resolver
                    <select
                      className="h-9 rounded-control border border-control-border bg-surface px-3 text-body"
                      value={dnsResolverChoice}
                      onChange={(event) => setDnsResolverChoice(event.target.value)}
                    >
                      {DNS_RESOLVER_PRESETS.map((preset) => (
                        <option key={preset.value || 'configured'} value={preset.value}>
                          {preset.label}
                        </option>
                      ))}
                    </select>
                  </label>
                  {dnsResolverChoice === 'custom' ? (
                    <div className="w-44">
                      <Input
                        label="Custom DNS IP"
                        value={dnsCustomResolver}
                        placeholder="1.0.0.1"
                        onChange={(event) => setDnsCustomResolver(event.target.value)}
                      />
                    </div>
                  ) : null}
                  <Button
                    type="submit"
                    isLoading={dnsStarting}
                    disabled={
                      dnsQuery.trim() === '' ||
                      dnsStarting ||
                      (dnsResolverChoice === 'custom' && dnsCustomResolver.trim() === '')
                    }
                  >
                    Look up DNS
                  </Button>
                </div>

                {/* Quick interactive record type pills */}
                <div
                  className="flex flex-wrap items-center gap-1.5"
                  role="group"
                  aria-label="DNS record type"
                >
                  {dnsRecordTypes.map((type) => (
                    <button
                      key={type}
                      type="button"
                      aria-pressed={dnsRecordType === type}
                      onClick={() => {
                        setDnsRecordType(type)
                        if (dnsQuery.trim() && !dnsStarting) {
                          void runDns(dnsQuery, type)
                        }
                      }}
                      className={`rounded-full px-2.5 py-1 text-label font-medium transition-colors ${
                        dnsRecordType === type
                          ? 'bg-primary text-on-primary'
                          : 'border border-border bg-surface text-ink hover:border-primary/50 hover:bg-background'
                      }`}
                    >
                      {type}
                    </button>
                  ))}
                </div>

                {configuredPrimary || configuredSecondary ? (
                  <p className="text-label text-muted">
                    Configured resolvers: primary{' '}
                    <span className="font-mono text-ink">{configuredPrimary || 'system'}</span>
                    {configuredSecondary ? (
                      <>
                        , secondary{' '}
                        <span className="font-mono text-ink">{configuredSecondary}</span>
                      </>
                    ) : null}
                  </p>
                ) : null}
                {dnsError ? (
                  <p role="alert" className="text-label text-status-down">
                    {dnsError}
                  </p>
                ) : null}
              </form>
            ) : null}

            {/* ---- IP Blacklist ---- */}
            {activeId === 'ip_blacklist' ? (
              <form
                className="flex flex-col gap-3"
                onSubmit={(event) => {
                  event.preventDefault()
                  void runIpBlacklist()
                }}
              >
                <div className="flex flex-wrap items-end gap-3">
                  <div className="min-w-60 max-w-sm flex-1">
                    <Input
                      label="Public IPv4 or IPv6 address"
                      value={ipBlacklistAddress}
                      placeholder="8.8.8.8 or 2606:4700:4700::1111"
                      onChange={(event) => setIpBlacklistAddress(event.target.value)}
                    />
                  </div>
                  <Button
                    type="submit"
                    isLoading={ipBlacklistStarting}
                    disabled={ipBlacklistAddress.trim() === '' || ipBlacklistStarting}
                  >
                    Check blocklists
                  </Button>
                </div>
                <p className="max-w-3xl text-label text-muted">
                  Only public IPs are accepted. Checks are sent to the listed DNSBL providers; the
                  current providers support IPv4 only, so IPv6 checks are reported as unsupported.
                </p>
                {ipBlacklistError ? (
                  <p role="alert" className="text-label text-status-down">
                    {ipBlacklistError}
                  </p>
                ) : null}
              </form>
            ) : null}

            {/* ---- MX Lookup ---- */}
            {activeId === 'mx_lookup' ? (
              <form
                className="flex flex-wrap items-end gap-3"
                onSubmit={(event) => {
                  event.preventDefault()
                  void runMx()
                }}
              >
                <div className="min-w-60 max-w-sm flex-1">
                  <Input
                    label="Domain"
                    value={mxDomain}
                    placeholder="example.com"
                    onChange={(event) => setMxDomain(event.target.value)}
                  />
                </div>
                <Button
                  type="submit"
                  isLoading={mxStarting}
                  disabled={mxDomain.trim() === '' || mxStarting}
                >
                  Look up MX
                </Button>
                <p className="w-full text-label text-muted">
                  Resolvers:{' '}
                  <span className="font-mono text-ink">
                    {configuredPrimary || 'System resolver'}
                  </span>
                  {configuredSecondary ? (
                    <>
                      {' '}
                      → fallback <span className="font-mono text-ink">{configuredSecondary}</span>
                    </>
                  ) : (
                    <>
                      {' '}
                      ·{' '}
                      <Link to="/settings" className="text-primary underline hover:no-underline">
                        Add a secondary resolver in Settings
                      </Link>
                    </>
                  )}
                </p>
                {mxError ? (
                  <p role="alert" className="w-full text-label text-status-down">
                    {mxError}
                  </p>
                ) : null}
              </form>
            ) : null}

            {/* ---- MAC Lookup ---- */}
            {activeId === 'mac_lookup' ? (
              <form
                className="flex flex-wrap items-end gap-3"
                onSubmit={(event) => {
                  event.preventDefault()
                  void runMac()
                }}
              >
                <div className="min-w-60 max-w-sm flex-1">
                  <Input
                    label="MAC address"
                    value={macAddress}
                    placeholder="00:11:22:33:44:55"
                    onChange={(event) => setMacAddress(event.target.value)}
                  />
                </div>
                <Button
                  type="submit"
                  isLoading={macStarting}
                  disabled={macAddress.trim() === '' || macStarting}
                >
                  Look up vendor
                </Button>
                {macError ? (
                  <p role="alert" className="w-full text-label text-status-down">
                    {macError}
                  </p>
                ) : null}
              </form>
            ) : null}

            {/* ---- SNTP Time Check ---- */}
            {activeId === 'sntp_lookup' ? (
              <form className="flex flex-col gap-3" onSubmit={(event) => void runSntp(event)}>
                <div className="flex flex-wrap items-end gap-3">
                  <label className="flex min-w-64 flex-col gap-1 text-label font-medium text-ink">
                    NTP pool organization
                    <select
                      className="h-9 rounded-control border border-control-border bg-surface px-3 text-body"
                      value={sntpOrg}
                      onChange={(event) => setSntpOrg(event.target.value)}
                    >
                      {ntpPools.map((org) => (
                        <option key={org.id} value={org.id}>
                          {org.label} ({org.servers.length} server
                          {org.servers.length === 1 ? '' : 's'})
                        </option>
                      ))}
                      <option value="configured">Configured single server (Settings)</option>
                    </select>
                  </label>
                  <Button type="submit" isLoading={sntpStarting} disabled={sntpStarting}>
                    Check NTP pool
                  </Button>
                </div>

                {selectedPoolOrg ? (
                  <div className="flex flex-wrap items-center gap-1.5 text-label text-muted">
                    <span>{selectedPoolOrg.description}:</span>
                    {selectedPoolOrg.servers.map((srv) => (
                      <span
                        key={srv}
                        className="rounded-full border border-border bg-background px-2 py-0.5 font-mono text-[11px] text-ink"
                      >
                        {srv}
                      </span>
                    ))}
                  </div>
                ) : (
                  <p className="text-label text-muted">
                    Uses the SNTP time server saved in{' '}
                    <Link to="/settings" className="text-primary underline hover:no-underline">
                      Settings
                    </Link>
                    . The system clock is never modified.
                  </p>
                )}

                {sntpError ? (
                  <p role="alert" className="text-label text-status-down">
                    {sntpError}
                  </p>
                ) : null}
              </form>
            ) : null}

            {/* ---- Port Scanner ---- */}
            {activeId === 'port_scan' ? (
              <form
                className="flex flex-col gap-3"
                onSubmit={(event) => {
                  event.preventDefault()
                  void runPortScan()
                }}
              >
                <div className="flex flex-wrap items-end gap-3">
                  <div className="w-56">
                    <Input
                      label="Target"
                      value={portTarget}
                      placeholder="127.0.0.1"
                      onChange={(event) => setPortTarget(event.target.value)}
                    />
                  </div>
                  <div className="w-60">
                    <Input
                      label="Ports or preset"
                      value={portList}
                      placeholder="common, web, mail, or 22,80,443"
                      onChange={(event) => setPortList(event.target.value)}
                    />
                  </div>
                  <Button
                    type="submit"
                    isLoading={portStarting}
                    disabled={portTarget.trim() === '' || portStarting}
                  >
                    Scan ports
                  </Button>
                </div>
                <div className="flex flex-wrap items-center gap-1.5 text-label text-muted">
                  <span>Presets:</span>
                  {PORT_PRESET_CHIPS.map((preset) => (
                    <button
                      key={preset}
                      type="button"
                      onClick={() => setPortList(preset)}
                      className={`rounded-full px-2.5 py-0.5 font-mono text-[11px] transition-colors ${
                        portList === preset
                          ? 'bg-primary text-on-primary'
                          : 'border border-border bg-background text-ink hover:border-primary/50'
                      }`}
                    >
                      {preset}
                    </button>
                  ))}
                </div>
                {portError ? (
                  <p role="alert" className="text-label text-status-down">
                    {portError}
                  </p>
                ) : null}
              </form>
            ) : null}

            {/* ---- IP Lookup ---- */}
            {activeId === 'ip_lookup' ? (
              <form
                className="flex flex-wrap items-end gap-3"
                onSubmit={(event) => {
                  event.preventDefault()
                  void runIpLookup()
                }}
              >
                <div className="min-w-60 max-w-sm flex-1">
                  <Input
                    label="IP address or hostname"
                    value={ipAddress}
                    placeholder="8.8.8.8 or example.com"
                    onChange={(event) => setIpAddress(event.target.value)}
                  />
                </div>
                <Button
                  type="submit"
                  isLoading={ipStarting}
                  disabled={ipAddress.trim() === '' || ipStarting}
                >
                  Look up IP
                </Button>
                {ipError ? (
                  <p role="alert" className="w-full text-label text-status-down">
                    {ipError}
                  </p>
                ) : null}
              </form>
            ) : null}

            {/* ---- Domain Whois ---- */}
            {activeId === 'domain_whois' ? (
              <form
                className="flex flex-wrap items-end gap-3"
                onSubmit={(event) => {
                  event.preventDefault()
                  void runWhois()
                }}
              >
                <div className="min-w-60 max-w-sm flex-1">
                  <Input
                    label="Domain"
                    value={whoisDomain}
                    placeholder="example.com"
                    onChange={(event) => setWhoisDomain(event.target.value)}
                  />
                </div>
                <Button
                  type="submit"
                  isLoading={whoisStarting}
                  disabled={whoisDomain.trim() === '' || whoisStarting}
                >
                  Look up Whois
                </Button>
                {whoisError ? (
                  <p role="alert" className="w-full text-label text-status-down">
                    {whoisError}
                  </p>
                ) : null}
              </form>
            ) : null}

            {/* ---- BGP Information ---- */}
            {activeId === 'bgp_info' ? (
              <form
                className="flex flex-wrap items-end gap-3"
                onSubmit={(event) => {
                  event.preventDefault()
                  void runBgpInfo()
                }}
              >
                <div className="w-48">
                  <Input
                    label="ASN"
                    value={bgpAsn}
                    placeholder="AS15169"
                    onChange={(event) => setBgpAsn(event.target.value)}
                  />
                </div>
                <div className="flex flex-wrap gap-1.5" role="group" aria-label="BGP views">
                  {BGP_VIEW_OPTIONS.map((option) => (
                    <Button
                      key={option.value}
                      type="button"
                      size="touch"
                      variant={bgpView === option.value ? 'primary' : 'secondary'}
                      disabled={bgpAsn.trim() === '' || bgpStarting}
                      onClick={() => void runBgpInfo(option.value)}
                    >
                      {option.label}
                    </Button>
                  ))}
                </div>
                {bgpError ? (
                  <p role="alert" className="w-full text-label text-status-down">
                    {bgpError}
                  </p>
                ) : null}
              </form>
            ) : null}

            {/* Quick-start example chips */}
            {activeNav.examples && activeNav.examples.length > 0 ? (
              <div className="flex flex-wrap items-center gap-1.5 text-label text-muted">
                <span>Try:</span>
                {activeNav.examples.map((sample: string) => (
                  <button
                    key={sample}
                    type="button"
                    onClick={() => applyExample(sample)}
                    className="rounded-full border border-border bg-background/60 px-2.5 py-0.5 font-mono text-[11px] text-ink transition-colors hover:border-primary hover:text-primary"
                  >
                    {sample}
                  </button>
                ))}
              </div>
            ) : null}

            {/* ---- Path Diagnostics ---- */}
            {activeId === 'path_diagnostics' ? (
              <div className="flex flex-col gap-3">
                <div className="flex flex-wrap items-end gap-2">
                  <label className="flex min-w-56 flex-col gap-1 text-label font-medium text-ink">
                    Target
                    <select
                      className="h-9 rounded-control border border-control-border bg-surface px-3 text-body"
                      value={pathTargetId}
                      onChange={(event) =>
                        setPathTargetId(event.target.value === '' ? '' : Number(event.target.value))
                      }
                    >
                      <option value="">Choose a target...</option>
                      {(targets.data ?? []).map((target) => (
                        <option key={target.id} value={target.id}>
                          {target.name} ({target.host_or_ip})
                        </option>
                      ))}
                    </select>
                  </label>
                  <Button
                    type="button"
                    isLoading={pathStarting}
                    disabled={pathTargetId === '' || pathStarting}
                    onClick={() => void runPath('mtr')}
                  >
                    MTR
                  </Button>
                  <Button
                    type="button"
                    variant="secondary"
                    disabled={pathTargetId === '' || pathStarting}
                    onClick={() => void runPath('pmtud')}
                  >
                    PMTUD
                  </Button>
                  <div className="w-28">
                    <Input
                      label="TCP port"
                      inputMode="numeric"
                      value={pathTcpPort}
                      onChange={(event) => setPathTcpPort(event.target.value)}
                    />
                  </div>
                  <Button
                    type="button"
                    variant="secondary"
                    disabled={pathTargetId === '' || pathStarting}
                    onClick={() => void runPath('tcp')}
                  >
                    TCP timing
                  </Button>
                </div>
                {pathError ? (
                  <p role="alert" className="text-label text-status-down">
                    {pathError}
                  </p>
                ) : null}
                {pathJob.isError ? (
                  <div
                    role="alert"
                    className="flex flex-wrap items-center gap-2 text-label text-status-down"
                  >
                    <span>
                      Could not retrieve diagnostic job status:{' '}
                      {pathJob.error instanceof ApiError
                        ? pathJob.error.message
                        : 'check the connection and retry.'}
                    </span>
                    <Button type="button" size="touch" onClick={() => void pathJob.refetch()}>
                      Retry status
                    </Button>
                  </div>
                ) : null}
                {pathTrace.isError ? (
                  <div
                    role="alert"
                    className="flex flex-wrap items-center gap-2 text-label text-status-down"
                  >
                    <span>
                      Could not retrieve path trace:{' '}
                      {pathTrace.error instanceof ApiError
                        ? pathTrace.error.message
                        : 'check the connection and retry.'}
                    </span>
                    <Button type="button" size="touch" onClick={() => void pathTrace.refetch()}>
                      Retry trace
                    </Button>
                  </div>
                ) : null}

                {pathJob.data ? (
                  <div className="border-t border-border pt-3">
                    <div className="flex flex-wrap items-center gap-2 text-label">
                      <Badge
                        tone={
                          pathJob.data.status === 'completed'
                            ? 'up'
                            : pathJob.data.status === 'failed'
                              ? 'down'
                              : 'warning'
                        }
                      >
                        {pathJob.data.status}
                      </Badge>
                      <span className="text-muted">job #{pathJob.data.id}</span>
                      {pathJob.data.error_detail ? (
                        <span className="text-status-down">{pathJob.data.error_detail}</span>
                      ) : null}
                    </div>
                    {pathJob.data.tool_type !== 'mtr' ? (
                      <PathJobSummary job={pathJob.data} />
                    ) : null}
                    {pathTrace.data ? (
                      <div className="mt-3 overflow-x-auto rounded-control border border-border">
                        <p className="border-b border-border bg-background/50 px-3 py-1.5 text-label text-muted">
                          path {pathTrace.data.path_hash?.slice(0, 12) ?? '-'} |{' '}
                          {pathTrace.data.hops.length} hops | {pathTrace.data.probes_per_hop}{' '}
                          probes/hop
                        </p>
                        <table className="w-full min-w-[760px] border-collapse text-label">
                          <thead className="bg-grid-header text-grid-header-text">
                            <tr>
                              {[
                                'Hop',
                                'Responder',
                                'Hostname',
                                'ASN',
                                'Sent/Recv',
                                'Loss',
                                'Min/Avg/Max/Last',
                                'Jitter',
                                'Status',
                                'Note',
                              ].map((heading) => (
                                <th key={heading} className="px-2 py-1 text-left">
                                  {heading}
                                </th>
                              ))}
                            </tr>
                          </thead>
                          <tbody>
                            {pathTrace.data.hops.map((hop) => (
                              <tr key={hop.hop_num} className="border-t border-border">
                                <td className="px-2 py-1">{hop.hop_num}</td>
                                <td className="px-2 py-1 font-mono">{hop.hop_ip ?? '*'}</td>
                                <td className="px-2 py-1">{hop.hop_hostname ?? '-'}</td>
                                <td className="px-2 py-1">
                                  {hop.asn === null ? '-' : `AS${hop.asn}`}
                                </td>
                                <td className="px-2 py-1 tabular-nums">
                                  {hop.recv_count}/{hop.sent_count}
                                </td>
                                <td className="px-2 py-1 tabular-nums">
                                  {hop.loss_pct.toFixed(1)}%
                                </td>
                                <td className="px-2 py-1 tabular-nums">
                                  {formatLatency(
                                    hop.rtt_min_us === null ? null : hop.rtt_min_us / 1000,
                                  )}{' '}
                                  /{' '}
                                  {formatLatency(
                                    hop.rtt_avg_us === null ? null : hop.rtt_avg_us / 1000,
                                  )}{' '}
                                  /{' '}
                                  {formatLatency(
                                    hop.rtt_max_us === null ? null : hop.rtt_max_us / 1000,
                                  )}{' '}
                                  /{' '}
                                  {formatLatency(
                                    hop.last_rtt_us === null ? null : hop.last_rtt_us / 1000,
                                  )}
                                </td>
                                <td className="px-2 py-1 tabular-nums">
                                  {formatLatency(
                                    hop.jitter_us === null ? null : hop.jitter_us / 1000,
                                  )}
                                </td>
                                <td className="px-2 py-1">
                                  <Badge tone={hopStatusLabel(hop.statuses).tone}>
                                    {hopStatusLabel(hop.statuses).label}
                                  </Badge>
                                </td>
                                <td className="px-2 py-1">
                                  {hop.probable_rate_limit ? (
                                    <Badge tone="warning">possible rate limit</Badge>
                                  ) : (
                                    '-'
                                  )}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    ) : null}
                  </div>
                ) : (
                  <p className="border-t border-border pt-3 text-body text-muted">
                    Choose a target and run MTR, PMTUD, or TCP timing to see results here.
                  </p>
                )}
              </div>
            ) : null}

            {/* ---- Inline Results for the active tool ---- */}
            {activeId !== 'path_diagnostics' ? (
              <div className="border-t border-border pt-4">
                {currentRunId === null ? (
                  <p className="text-body text-muted">
                    Run {activeNav.label} above to display live results here.
                  </p>
                ) : (
                  <div className="flex flex-col gap-3">
                    {/* Result toolbar */}
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2 text-label">
                        {finished ? (
                          <Badge
                            tone={
                              finished.ok === false || finished.reached === false ? 'down' : 'up'
                            }
                          >
                            {finished.tool === 'mac_lookup' ||
                            finished.tool === 'mx_lookup' ||
                            finished.tool === 'dns_lookup' ||
                            finished.tool === 'sntp_lookup' ||
                            finished.tool === 'ip_lookup' ||
                            finished.tool === 'whatismyip' ||
                            finished.tool === 'ip_blacklist' ||
                            finished.tool === 'domain_whois' ||
                            finished.tool === 'bgp_info'
                              ? finished.ok === false
                                ? 'Lookup unavailable'
                                : finished.partial
                                  ? 'Partial result'
                                  : 'Lookup complete'
                              : finished.tool === 'port_scan'
                                ? finished.ok === false
                                  ? 'Scan unavailable'
                                  : 'Scan complete'
                                : finished.tool === 'nslookup'
                                  ? finished.ok
                                    ? 'Resolved'
                                    : 'Lookup failed'
                                  : finished.reached
                                    ? 'Destination reached'
                                    : 'Finished - destination did not answer'}
                          </Badge>
                        ) : activeIsStreaming ? (
                          <span className="inline-flex items-center gap-1.5 text-muted">
                            <Loader2 aria-hidden="true" className="size-3.5 animate-spin" />
                            Streaming output…
                          </span>
                        ) : null}

                        {finished?.duration_ms !== undefined ? (
                          <span className="rounded-full bg-background px-2 py-0.5 text-muted">
                            {finished.duration_ms.toFixed(0)} ms total
                          </span>
                        ) : null}
                      </div>

                      {runEvents.length > 0 ? (
                        <div className="flex flex-wrap items-center gap-1.5">
                          <Button
                            type="button"
                            size="touch"
                            variant="ghost"
                            onClick={() => void handleCopyJson()}
                          >
                            {copiedJson ? (
                              <>
                                <Check aria-hidden="true" className="size-3.5 text-status-up" />
                                Copied
                              </>
                            ) : (
                              <>
                                <Copy aria-hidden="true" className="size-3.5" />
                                Copy JSON
                              </>
                            )}
                          </Button>
                          <Button
                            type="button"
                            size="touch"
                            variant="ghost"
                            onClick={handleExportCsv}
                          >
                            <Download aria-hidden="true" className="size-3.5" />
                            Export CSV
                          </Button>
                          <Button
                            type="button"
                            size="touch"
                            variant="ghost"
                            onClick={() => clearCurrentResult(activeId)}
                          >
                            <Trash2 aria-hidden="true" className="size-3.5" />
                            Clear
                          </Button>
                        </div>
                      ) : null}
                    </div>

                    {toolRunErrorMessage ? (
                      <div
                        role="alert"
                        className="flex flex-wrap items-center gap-2 rounded-control border border-danger/40 bg-danger/10 px-3 py-2 text-body text-danger"
                      >
                        <span>{toolRunErrorMessage}</span>
                        {!toolRunNotFound ? (
                          <Button
                            type="button"
                            size="touch"
                            variant="secondary"
                            onClick={() => void toolRun.refetch()}
                          >
                            Retry recovery
                          </Button>
                        ) : null}
                      </div>
                    ) : null}

                    {STREAM_FILTER_TOOLS.has(activeId) ? (
                      <div className="flex flex-wrap items-end justify-between gap-3">
                        <div className="w-64">
                          <Input
                            label="Search the output"
                            type="search"
                            value={search}
                            onChange={(event) => setSearch(event.target.value)}
                          />
                        </div>
                        <div className="flex gap-1" role="group" aria-label="Filter the output">
                          {FILTERS.map((option) => (
                            <Button
                              key={option.value}
                              size="touch"
                              variant={filter === option.value ? 'primary' : 'secondary'}
                              aria-pressed={filter === option.value}
                              onClick={() => setFilter(option.value)}
                            >
                              {option.label}
                            </Button>
                          ))}
                        </div>
                      </div>
                    ) : null}

                    {runEvents.length === 0 && toolRunErrorMessage ? null : runEvents.length ===
                      0 ? (
                      <p className="text-body text-muted">Waiting for output…</p>
                    ) : visibleEvents.length === 0 ? (
                      <p className="text-body text-muted">Nothing matches.</p>
                    ) : (
                      <ToolResults
                        tool={activeId}
                        events={visibleEvents}
                        lookupResult={lookupResult}
                        dnsResult={dnsResult}
                        macResult={macResult}
                        mxResult={mxResult}
                        sntpResult={sntpResult}
                        portResult={portResult}
                        ipResult={ipResult}
                        whatismyipResult={whatIsMyIpResult}
                        ipBlacklistResult={ipBlacklistResult}
                        whoisResult={whoisResult}
                        bgpResult={bgpResult}
                        onSelectBgpAsn={(asn) => void runBgpInfo(bgpView, asn)}
                        onPivot={handlePivot}
                      />
                    )}

                    {failedEvents.map((event) => (
                      <p
                        key={`${event.run_id}-failed`}
                        role="alert"
                        className="rounded-control border border-danger/40 bg-danger/10 px-3 py-2 text-body text-danger"
                      >
                        {event.error ?? 'The tool stopped unexpectedly.'}
                      </p>
                    ))}
                  </div>
                )}
              </div>
            ) : null}
          </Card>

          {lookupStatus.data &&
          (activeId === 'mac_lookup' ||
            activeId === 'ip_lookup' ||
            activeId === 'whatismyip' ||
            activeId === 'ip_blacklist') ? (
            <p className="px-1 text-label text-muted">
              Attribution: {lookupStatus.data.attribution.oui} |{' '}
              {lookupStatus.data.attribution.geoip}
              {lookupStatus.data.attribution.ipinfo
                ? ` | ${lookupStatus.data.attribution.ipinfo}`
                : ''}
            </p>
          ) : null}
        </section>
      </div>
    </div>
  )
}
