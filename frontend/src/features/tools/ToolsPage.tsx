import { useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'

import { Badge, Button, Card, Input } from '@/components'
import { useLiveStatus } from '@/features/live/useLiveStatus'
import { useTargets } from '@/features/targets/useTargets'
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
  startBgpInfo,
  startDomainWhois,
  startIpLookup,
  startMacLookup,
  startMxLookup,
  startNslookup,
  startPathping,
  startPing,
  startPortScan,
  startSntpLookup,
  startTraceroute,
} from '@/services/tools'
import { PathJobSummary, ToolResults } from '@/features/tools/ToolResults'
import { hopStatusLabel } from '@/features/tools/toolStatus'
import type { BgpView, LookupSourcePolicyState, ToolEvent } from '@/types/tools'
import { formatLatency } from '@/utils/format'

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
  ]
    .filter(Boolean)
    .join(' ')
    .toLowerCase()
}

type Filter = 'all' | 'replies' | 'failures'

const FILTERS: { value: Filter; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'replies', label: 'Replies' },
  { value: 'failures', label: 'Failures' },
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

function isReply(event: ToolEvent): boolean {
  if (event.event === 'result') return !event.error
  return event.outcome === 'reply' || event.outcome === 'hop'
}

function SourceStatusBadge({ state }: { state: LookupSourcePolicyState | undefined }) {
  if (!state) return null
  return state.enabled ? <Badge tone="up">Enabled</Badge> : <Badge tone="warning">Disabled</Badge>
}

export function ToolsPage() {
  const { toolEvents, isConnected } = useLiveStatus()

  const [address, setAddress] = useState('')
  const [count, setCount] = useState('4')
  const [runId, setRunId] = useState<string | null>(null)
  const [isStarting, setIsStarting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState<Filter>('all')
  const [pathTargetId, setPathTargetId] = useState<number | ''>('')
  const [pathJobId, setPathJobId] = useState<number | null>(null)
  const [pathError, setPathError] = useState<string | null>(null)
  const [pathStarting, setPathStarting] = useState(false)
  const [pathTcpPort, setPathTcpPort] = useState('443')
  const [macAddress, setMacAddress] = useState('')
  const [macError, setMacError] = useState<string | null>(null)
  const [macStarting, setMacStarting] = useState(false)
  const [mxDomain, setMxDomain] = useState('')
  const [mxError, setMxError] = useState<string | null>(null)
  const [mxStarting, setMxStarting] = useState(false)
  const [sntpError, setSntpError] = useState<string | null>(null)
  const [sntpStarting, setSntpStarting] = useState(false)
  const [portTarget, setPortTarget] = useState('127.0.0.1')
  const [portList, setPortList] = useState('common')
  const [portStarting, setPortStarting] = useState(false)
  const [portError, setPortError] = useState<string | null>(null)
  const [ipAddress, setIpAddress] = useState('')
  const [ipError, setIpError] = useState<string | null>(null)
  const [ipStarting, setIpStarting] = useState(false)
  const [whoisDomain, setWhoisDomain] = useState('')
  const [whoisError, setWhoisError] = useState<string | null>(null)
  const [whoisStarting, setWhoisStarting] = useState(false)
  const [bgpAsn, setBgpAsn] = useState('AS15169')
  const [bgpView, setBgpView] = useState<BgpView>('info')
  const [bgpError, setBgpError] = useState<string | null>(null)
  const [bgpStarting, setBgpStarting] = useState(false)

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

  const runEvents = useMemo(
    () => (runId === null ? [] : toolEvents.filter((event) => event.run_id === runId)),
    [toolEvents, runId],
  )
  const finished = useMemo(
    () => [...runEvents].reverse().find((event) => event.event === 'finished'),
    [runEvents],
  )
  const lookupResult = useMemo(
    () => runEvents.find((event) => event.tool === 'nslookup' && event.event === 'result'),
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
  const whoisResult = useMemo(
    () => runEvents.find((event) => event.tool === 'domain_whois' && event.event === 'result'),
    [runEvents],
  )
  const bgpResult = useMemo(
    () => runEvents.find((event) => event.tool === 'bgp_info' && event.event === 'result'),
    [runEvents],
  )

  const visible = useMemo(() => {
    const term = search.trim().toLowerCase()

    return runEvents.filter((event) => {
      if (filter === 'replies' && event.event !== 'finished' && !isReply(event)) return false
      if (filter === 'failures' && event.event !== 'finished' && isReply(event)) return false
      return term === '' || eventSearchText(event).includes(term)
    })
  }, [runEvents, search, filter])

  const activeTool = finished?.tool ?? runEvents[0]?.tool ?? null
  const sources = lookupStatus.data?.sources

  async function run(kind: 'ping' | 'traceroute' | 'pathping' | 'nslookup') {
    setError(null)
    setIsStarting(true)

    try {
      const target = address.trim()
      const started =
        kind === 'ping'
          ? await startPing(target, Number(count))
          : kind === 'traceroute'
            ? await startTraceroute(target)
            : kind === 'pathping'
              ? await startPathping(target)
              : await startNslookup(target)
      setRunId(started.run_id)
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Could not start the tool.')
    } finally {
      setIsStarting(false)
    }
  }

  async function runMac(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setMacError(null)
    setMacStarting(true)
    try {
      const started = await startMacLookup(macAddress.trim())
      setRunId(started.run_id)
    } catch (caught) {
      setMacError(
        caught instanceof ApiError ? caught.message : 'Could not look up the MAC address.',
      )
    } finally {
      setMacStarting(false)
    }
  }

  async function runMx(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setMxError(null)
    setMxStarting(true)
    try {
      const started = await startMxLookup(mxDomain.trim())
      setRunId(started.run_id)
    } catch (caught) {
      setMxError(caught instanceof ApiError ? caught.message : 'Could not look up the MX records.')
    } finally {
      setMxStarting(false)
    }
  }

  async function runSntp() {
    setSntpError(null)
    setSntpStarting(true)
    try {
      const started = await startSntpLookup()
      setRunId(started.run_id)
    } catch (caught) {
      setSntpError(caught instanceof ApiError ? caught.message : 'Could not check the time.')
    } finally {
      setSntpStarting(false)
    }
  }

  async function runPortScan(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setPortError(null)
    setPortStarting(true)
    try {
      const started = await startPortScan(portTarget.trim(), portList.trim() || undefined)
      setRunId(started.run_id)
    } catch (caught) {
      setPortError(caught instanceof ApiError ? caught.message : 'Could not start the port scan.')
    } finally {
      setPortStarting(false)
    }
  }

  async function runIpLookup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setIpError(null)
    setIpStarting(true)
    try {
      const started = await startIpLookup(ipAddress.trim())
      setRunId(started.run_id)
    } catch (caught) {
      setIpError(caught instanceof ApiError ? caught.message : 'Could not start the IP lookup.')
    } finally {
      setIpStarting(false)
    }
  }

  async function runWhois(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setWhoisError(null)
    setWhoisStarting(true)
    try {
      const started = await startDomainWhois(whoisDomain.trim())
      setRunId(started.run_id)
    } catch (caught) {
      setWhoisError(
        caught instanceof ApiError ? caught.message : 'Could not start the domain WHOIS lookup.',
      )
    } finally {
      setWhoisStarting(false)
    }
  }

  async function runBgpInfo(viewOverride?: BgpView) {
    setBgpError(null)
    setBgpStarting(true)
    const activeView = viewOverride ?? bgpView
    if (viewOverride) setBgpView(viewOverride)
    try {
      const started = await startBgpInfo(bgpAsn.trim(), activeView)
      setRunId(started.run_id)
    } catch (caught) {
      setBgpError(caught instanceof ApiError ? caught.message : 'Could not start the BGP lookup.')
    } finally {
      setBgpStarting(false)
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    await run('ping')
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

  return (
    <div className="flex w-full flex-col gap-4">
      <Card>
        <form className="flex flex-wrap items-end gap-3" onSubmit={handleSubmit}>
          <div className="w-64">
            <Input
              label="Address"
              value={address}
              placeholder="10.0.0.1 or a hostname"
              onChange={(event) => setAddress(event.target.value)}
            />
          </div>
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
          <Button type="submit" isLoading={isStarting} disabled={address.trim() === ''}>
            Ping
          </Button>
          <Button
            type="button"
            variant="secondary"
            disabled={address.trim() === '' || isStarting}
            onClick={() => void run('traceroute')}
          >
            Traceroute
          </Button>
          <Button
            type="button"
            variant="secondary"
            disabled={address.trim() === '' || isStarting}
            onClick={() => void run('pathping')}
          >
            Pathping
          </Button>
          <Button
            type="button"
            variant="secondary"
            disabled={address.trim() === '' || isStarting}
            onClick={() => void run('nslookup')}
          >
            NSLookup
          </Button>
        </form>

        {error ? <p className="mt-2 text-label text-status-down">{error}</p> : null}
        {!isConnected && runId !== null ? (
          <p className="mt-2 text-label text-status-warning">
            Connection lost. Output will resume when it reconnects.
          </p>
        ) : null}
      </Card>

      {lookupStatus.data ? (
        <Card>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-label font-medium text-ink">
              External lookups:{' '}
              {lookupStatus.data.external_lookups ? (
                <Badge tone="up">Enabled</Badge>
              ) : (
                <>
                  <Badge tone="warning">Disabled (air-gapped default)</Badge>{' '}
                  <Link to="/settings" className="ml-1 text-primary underline">
                    Enable in Settings
                  </Link>
                </>
              )}
            </p>
            <p className="text-label text-muted">
              External RDAP, WHOIS and BGP queries disclose the queried target and source IP to
              third parties.
            </p>
          </div>
          <p className="mt-1 text-label text-muted">
            Attribution: {lookupStatus.data.attribution.oui} | {lookupStatus.data.attribution.geoip}
            {lookupStatus.data.attribution.ipinfo
              ? ` | ${lookupStatus.data.attribution.ipinfo}`
              : ''}
          </p>
        </Card>
      ) : null}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <div className="mb-2 flex items-center justify-between gap-2">
            <p className="text-section-title">MAC vendor lookup</p>
            <SourceStatusBadge state={sources?.mac_lookup} />
          </div>
          <p className="mb-3 text-label text-muted">
            Resolves the IEEE OUI assignment (MA-L/MA-M/MA-S) from the bundled registry. Nothing
            leaves this machine.
          </p>
          {sources?.mac_lookup && !sources.mac_lookup.enabled && sources.mac_lookup.reason ? (
            <p className="mb-2 text-label text-status-warning">{sources.mac_lookup.reason}</p>
          ) : null}
          <form className="flex flex-wrap items-end gap-3" onSubmit={(event) => void runMac(event)}>
            <div className="w-72">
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
          </form>
          {macError ? (
            <p role="alert" className="mt-2 text-label text-status-down">
              {macError}
            </p>
          ) : null}
        </Card>

        <Card>
          <div className="mb-2 flex items-center justify-between gap-2">
            <p className="text-section-title">MX lookup</p>
            <SourceStatusBadge state={sources?.mx_lookup} />
          </div>
          <p className="mb-3 text-label text-muted">
            Queries the configured DNS resolver for mail exchangers (UDP with TCP fallback).
          </p>
          {sources?.mx_lookup && !sources.mx_lookup.enabled && sources.mx_lookup.reason ? (
            <p className="mb-2 text-label text-status-warning">{sources.mx_lookup.reason}</p>
          ) : null}
          <form className="flex flex-wrap items-end gap-3" onSubmit={(event) => void runMx(event)}>
            <div className="w-72">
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
          </form>
          {mxError ? (
            <p role="alert" className="mt-2 text-label text-status-down">
              {mxError}
            </p>
          ) : null}
        </Card>

        <Card>
          <div className="mb-2 flex items-center justify-between gap-2">
            <p className="text-section-title">SNTP time check</p>
            <SourceStatusBadge state={sources?.sntp_lookup} />
          </div>
          <p className="mb-3 text-label text-muted">
            Sends one read-only request to the configured time server. The system clock is never
            changed.
          </p>
          {sources?.sntp_lookup && !sources.sntp_lookup.enabled && sources.sntp_lookup.reason ? (
            <p className="mb-2 text-label text-status-warning">{sources.sntp_lookup.reason}</p>
          ) : null}
          <Button
            type="button"
            isLoading={sntpStarting}
            disabled={sntpStarting}
            onClick={() => void runSntp()}
          >
            Check time
          </Button>
          {sntpError ? (
            <p role="alert" className="mt-2 text-label text-status-down">
              {sntpError}
            </p>
          ) : null}
        </Card>

        <Card>
          <div className="mb-2 flex items-center justify-between gap-2">
            <p className="text-section-title">Port scanner</p>
            <SourceStatusBadge state={sources?.port_scan_local} />
          </div>
          <p className="mb-3 text-label text-muted">
            Authorised hosts only. Bounded TCP connect scan (up to 100 ports). Local networks are
            allowed by default; public addresses require remote scanning enabled.
          </p>
          <form
            className="flex flex-wrap items-end gap-3"
            onSubmit={(event) => void runPortScan(event)}
          >
            <div className="w-56">
              <Input
                label="Target"
                value={portTarget}
                placeholder="127.0.0.1"
                onChange={(event) => setPortTarget(event.target.value)}
              />
            </div>
            <div className="w-56">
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
          </form>
          {portError ? (
            <p role="alert" className="mt-2 text-label text-status-down">
              {portError}
            </p>
          ) : null}
        </Card>

        <Card>
          <div className="mb-2 flex items-center justify-between gap-2">
            <p className="text-section-title">IP lookup</p>
            <SourceStatusBadge state={sources?.ip_lookup} />
          </div>
          <p className="mb-3 text-label text-muted">
            Combines local scope classification, IPinfo.io Lite &amp; Free geolocation/ASN,
            RDAP/port-43 registration and offline GeoIP. Private addresses never leave this machine.
          </p>
          {sources?.ip_lookup && !sources.ip_lookup.enabled && sources.ip_lookup.reason ? (
            <p className="mb-2 text-label text-status-warning">{sources.ip_lookup.reason}</p>
          ) : null}
          <form
            className="flex flex-wrap items-end gap-3"
            onSubmit={(event) => void runIpLookup(event)}
          >
            <div className="w-72">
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
          </form>
          {ipError ? (
            <p role="alert" className="mt-2 text-label text-status-down">
              {ipError}
            </p>
          ) : null}
        </Card>

        <Card>
          <div className="mb-2 flex items-center justify-between gap-2">
            <p className="text-section-title">Domain Whois</p>
            <SourceStatusBadge state={sources?.domain_whois} />
          </div>
          <p className="mb-3 text-label text-muted">
            Queries RDAP via IANA dns.json bootstrap with bounded port-43 fallback. Redacted
            registrant fields are labelled explicitly.
          </p>
          {sources?.domain_whois && !sources.domain_whois.enabled && sources.domain_whois.reason ? (
            <p className="mb-2 text-label text-status-warning">{sources.domain_whois.reason}</p>
          ) : null}
          <form
            className="flex flex-wrap items-end gap-3"
            onSubmit={(event) => void runWhois(event)}
          >
            <div className="w-72">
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
          </form>
          {whoisError ? (
            <p role="alert" className="mt-2 text-label text-status-down">
              {whoisError}
            </p>
          ) : null}
        </Card>
      </div>

      <Card>
        <div className="mb-2 flex items-center justify-between gap-2">
          <p className="text-section-title">BGP information</p>
          <SourceStatusBadge state={sources?.bgp_info} />
        </div>
        <p className="mb-3 text-label text-muted">
          RouteViews JSON supplies IPv4/IPv6 prefixes and peers; RDAP supplies ASN Info and Whois;
          Graph v4/v6 open validated external HE.net links.
        </p>
        {sources?.bgp_info && !sources.bgp_info.enabled && sources.bgp_info.reason ? (
          <p className="mb-2 text-label text-status-warning">{sources.bgp_info.reason}</p>
        ) : null}
        <form
          className="flex flex-wrap items-end gap-3"
          onSubmit={(event) => {
            event.preventDefault()
            void runBgpInfo()
          }}
        >
          <div className="w-56">
            <Input
              label="ASN"
              value={bgpAsn}
              placeholder="AS15169"
              onChange={(event) => setBgpAsn(event.target.value)}
            />
          </div>
          <div className="flex flex-wrap gap-1" role="group" aria-label="BGP views">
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
        </form>
        {bgpError ? (
          <p role="alert" className="mt-2 text-label text-status-down">
            {bgpError}
          </p>
        ) : null}
      </Card>

      <Card>
        <p className="mb-2 text-section-title">Path diagnostics</p>
        <p className="mb-3 text-label text-muted">
          Queued separately from ping. MTR is ICMP with repeated probes per hop; PMTUD uses DF
          sizes; TCP timing measures SYN-to-SYN-ACK on the chosen port.
        </p>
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
          <Input
            label="TCP port"
            inputMode="numeric"
            value={pathTcpPort}
            onChange={(event) => setPathTcpPort(event.target.value)}
          />
          <Button
            type="button"
            variant="secondary"
            disabled={pathTargetId === '' || pathStarting}
            onClick={() => void runPath('tcp')}
          >
            TCP timing
          </Button>
        </div>
        {pathError ? <p className="mt-2 text-label text-status-down">{pathError}</p> : null}
        {pathJob.data ? (
          <div className="mt-3 flex flex-wrap items-center gap-2 text-label">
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
        ) : null}
        {pathJob.data && pathJob.data.tool_type !== 'mtr' ? (
          <PathJobSummary job={pathJob.data} />
        ) : null}
        {pathTrace.data ? (
          <div className="mt-3 overflow-x-auto">
            <p className="mb-2 text-label text-muted">
              path {pathTrace.data.path_hash?.slice(0, 12) ?? '-'} | {pathTrace.data.hops.length}{' '}
              hops | {pathTrace.data.probes_per_hop} probes/hop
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
                    <td className="px-2 py-1">{hop.asn === null ? '-' : `AS${hop.asn}`}</td>
                    <td className="px-2 py-1 tabular-nums">
                      {hop.recv_count}/{hop.sent_count}
                    </td>
                    <td className="px-2 py-1 tabular-nums">{hop.loss_pct.toFixed(1)}%</td>
                    <td className="px-2 py-1 tabular-nums">
                      {formatLatency(hop.rtt_min_us === null ? null : hop.rtt_min_us / 1000)} /{' '}
                      {formatLatency(hop.rtt_avg_us === null ? null : hop.rtt_avg_us / 1000)} /{' '}
                      {formatLatency(hop.rtt_max_us === null ? null : hop.rtt_max_us / 1000)} /{' '}
                      {formatLatency(hop.last_rtt_us === null ? null : hop.last_rtt_us / 1000)}
                    </td>
                    <td className="px-2 py-1 tabular-nums">
                      {formatLatency(hop.jitter_us === null ? null : hop.jitter_us / 1000)}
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
      </Card>

      {runId !== null ? (
        <Card>
          <div className="mb-2 flex flex-wrap items-end justify-between gap-3">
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

          {runEvents.length === 0 ? (
            <p className="text-body text-muted">Waiting for output...</p>
          ) : visible.length === 0 ? (
            <p className="text-body text-muted">Nothing matches.</p>
          ) : (
            <ToolResults
              tool={activeTool}
              events={visible}
              lookupResult={lookupResult}
              macResult={macResult}
              mxResult={mxResult}
              sntpResult={sntpResult}
              portResult={portResult}
              ipResult={ipResult}
              whoisResult={whoisResult}
              bgpResult={bgpResult}
            />
          )}

          {runEvents
            .filter((event) => event.event === 'failed')
            .map((event) => (
              <p
                key={`${event.run_id}-failed`}
                role="alert"
                className="mt-3 rounded-control border border-danger/40 bg-danger/10 px-3 py-2 text-body text-danger"
              >
                {event.error ?? 'The tool stopped unexpectedly.'}
              </p>
            ))}

          {finished ? (
            <div className="mt-3 flex flex-wrap gap-2 text-label">
              <Badge tone={finished.ok === false || finished.reached === false ? 'down' : 'up'}>
                {finished.tool === 'mac_lookup' ||
                finished.tool === 'mx_lookup' ||
                finished.tool === 'sntp_lookup' ||
                finished.tool === 'ip_lookup' ||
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
              {finished.sent !== undefined ? (
                <span className="rounded-full bg-background px-2 py-0.5">sent {finished.sent}</span>
              ) : null}
              {finished.received !== undefined ? (
                <span className="rounded-full bg-background px-2 py-0.5">
                  received {finished.received}
                </span>
              ) : null}
              {finished.loss_pct !== undefined ? (
                <span className="rounded-full bg-background px-2 py-0.5">
                  loss {finished.loss_pct.toFixed(1)}%
                </span>
              ) : null}
              {finished.min_rtt_ms !== null && finished.min_rtt_ms !== undefined ? (
                <span className="rounded-full bg-background px-2 py-0.5">
                  min/avg/max {formatLatency(finished.min_rtt_ms)} /{' '}
                  {formatLatency(finished.avg_rtt_ms ?? null)} /{' '}
                  {formatLatency(finished.max_rtt_ms ?? null)}
                </span>
              ) : null}
              {finished.jitter_ms !== null && finished.jitter_ms !== undefined ? (
                <span className="rounded-full bg-background px-2 py-0.5">
                  jitter {formatLatency(finished.jitter_ms)}
                </span>
              ) : null}
              {finished.duration_ms !== undefined ? (
                <span className="rounded-full bg-background px-2 py-0.5">
                  {finished.duration_ms.toFixed(0)} ms total
                </span>
              ) : null}
            </div>
          ) : null}
        </Card>
      ) : null}
    </div>
  )
}
