import { useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { useQuery } from '@tanstack/react-query'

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
import { startNslookup, startPathping, startPing, startTraceroute } from '@/services/tools'
import { PathJobSummary, ToolResults } from '@/features/tools/ToolResults'
import { hopStatusLabel } from '@/features/tools/toolStatus'
import type { ToolEvent } from '@/types/tools'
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

function isReply(event: ToolEvent): boolean {
  if (event.event === 'result') return !event.error
  return event.outcome === 'reply' || event.outcome === 'hop'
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

  const targets = useTargets()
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

  const visible = useMemo(() => {
    const term = search.trim().toLowerCase()

    return runEvents.filter((event) => {
      if (filter === 'replies' && event.event !== 'finished' && !isReply(event)) return false
      if (filter === 'failures' && event.event !== 'finished' && isReply(event)) return false
      return term === '' || eventSearchText(event).includes(term)
    })
  }, [runEvents, search, filter])

  const activeTool = finished?.tool ?? runEvents[0]?.tool ?? null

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
            <ToolResults tool={activeTool} events={visible} lookupResult={lookupResult} />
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
                {finished.tool === 'nslookup'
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
