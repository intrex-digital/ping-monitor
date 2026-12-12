import { useMemo, useState } from 'react'
import type { FormEvent } from 'react'

import { Badge, Button, Card, Input } from '@/components'
import { useLiveStatus } from '@/features/live/useLiveStatus'
import { ApiError } from '@/services/api'
import { startNslookup, startPathping, startPing, startTraceroute } from '@/services/tools'
import type { ToolEvent } from '@/types/tools'
import { formatLatency, formatTime } from '@/utils/format'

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

/** One line of output, in words a person reads rather than a raw event. */
function describe(event: ToolEvent): string {
  if (event.event === 'started') {
    const details = [
      event.timeout_ms === undefined ? null : `timeout ${String(event.timeout_ms)} ms`,
      event.count === undefined ? null : `${String(event.count)} packets`,
      event.probes === undefined ? null : `${String(event.probes)} probes per hop`,
      event.resolver === undefined ? null : `via ${event.resolver}`,
    ].filter(Boolean)
    return `Starting ${event.tool} to ${event.address ?? ''}${details.length ? ` (${details.join(', ')})` : ''}`
  }
  if (event.event === 'failed') {
    return `Stopped: ${event.error ?? 'the tool failed'}`
  }
  if (event.event === 'finished') {
    const summary = [
      event.sent === undefined ? null : `sent ${String(event.sent)}`,
      event.received === undefined ? null : `received ${String(event.received)}`,
      event.loss_pct === undefined ? null : `loss ${event.loss_pct.toFixed(1)}%`,
      event.min_rtt_ms === null || event.min_rtt_ms === undefined
        ? null
        : `min/avg/max ${formatLatency(event.min_rtt_ms)} / ${formatLatency(event.avg_rtt_ms ?? null)} / ${formatLatency(event.max_rtt_ms ?? null)}`,
      event.jitter_ms === null || event.jitter_ms === undefined
        ? null
        : `jitter ${formatLatency(event.jitter_ms)}`,
      event.duration_ms === undefined ? null : `${event.duration_ms.toFixed(0)} ms`,
    ].filter(Boolean)
    if (event.tool === 'traceroute' || event.tool === 'pathping') {
      return `Finished: ${event.reached === true ? 'the destination answered' : 'the destination did not answer'}${summary.length ? ` (${summary.join(', ')})` : ''}`
    }
    if (event.tool === 'nslookup') {
      return `Finished: ${event.ok === true ? `${String(event.found ?? 0)} address(es) found` : 'lookup failed'}${event.duration_ms === undefined ? '' : ` in ${event.duration_ms.toFixed(0)} ms`}`
    }
    return `Finished${summary.length ? ` (${summary.join(', ')})` : ''}`
  }

  if (event.tool === 'nslookup' && event.event === 'result') {
    return `${event.query ?? event.address ?? ''} → ${event.addresses?.length ? event.addresses.join(', ') : 'no address'} | ${event.lookup_ms === undefined ? 'lookup time unknown' : `${event.lookup_ms.toFixed(2)} ms`}${event.error ? ` | ${event.error}` : ''}`
  }

  if (event.tool === 'pathping') {
    const latency =
      event.avg_rtt_ms === null || event.avg_rtt_ms === undefined
        ? 'no RTT'
        : `min/avg/max ${formatLatency(event.min_rtt_ms ?? null)} / ${formatLatency(event.avg_rtt_ms)} / ${formatLatency(event.max_rtt_ms ?? null)}`
    return `${String(event.hop).padStart(2, ' ')}  ${(event.address ?? '*').padEnd(16, ' ')}  ${String(event.received ?? 0)}/${String(event.sent ?? 0)}  loss ${(event.loss_pct ?? 0).toFixed(1)}%  ${latency}  ${event.detail ?? ''}`
  }

  if (event.tool === 'traceroute') {
    const address = event.address ?? '*'
    const latency = event.outcome === 'timeout' ? 'timed out' : formatLatency(event.rtt_ms ?? null)
    const status = event.status_text ? ` [${event.status_text}]` : ''
    return `${String(event.hop).padStart(2, ' ')}  ${address.padEnd(16, ' ')}  ${latency}${status}${event.error ? `  ${event.error}` : ''}`
  }

  const sequence = String(event.sequence ?? '?').padStart(2, ' ')
  const status = event.status_text ? ` [${event.status_text}]` : ''
  const at = event.at === undefined ? '' : `  ${formatTime(event.at)}`
  if (event.outcome === 'reply') {
    return `${sequence}  reply  ${formatLatency(event.rtt_ms ?? null)}  from ${event.address ?? '?'}${status}${at}`
  }
  if (event.outcome === 'timeout') {
    return `${sequence}  timeout  after ${String(event.timeout_ms ?? '')} ms${at}`
  }
  return `${sequence}  error  ${event.error ?? ''}${status}${at}`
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

    return runEvents
      .map((event) => ({ event, text: describe(event) }))
      .filter(({ event, text }) => {
        if (filter === 'replies' && event.event !== 'finished' && !isReply(event)) return false
        if (filter === 'failures' && event.event !== 'finished' && isReply(event)) return false
        return term === '' || text.toLowerCase().includes(term)
      })
  }, [runEvents, search, filter])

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

          {visible.length === 0 ? (
            <p className="text-body text-muted">
              {runEvents.length === 0 ? 'Waiting for output…' : 'Nothing matches.'}
            </p>
          ) : (
            <>
              {lookupResult ? (
                <div className="mb-3 rounded-control border border-border bg-background p-3 text-body">
                  <p>
                    <span className="text-muted">Query:</span> {lookupResult.query ?? '—'}
                  </p>
                  <p>
                    <span className="text-muted">Addresses:</span>{' '}
                    {lookupResult.addresses?.length ? lookupResult.addresses.join(', ') : 'none'}
                  </p>
                  <p className="text-label text-muted">
                    {lookupResult.resolver ?? 'system DNS'} ·{' '}
                    {lookupResult.lookup_ms === undefined
                      ? 'lookup time unknown'
                      : `${lookupResult.lookup_ms.toFixed(2)} ms`}
                    {lookupResult.error ? ` · ${lookupResult.error}` : ''}
                  </p>
                </div>
              ) : null}

              {finished ? (
                <div className="mb-3 flex flex-wrap gap-2 text-label">
                  <Badge tone={finished.ok === false || finished.reached === false ? 'down' : 'up'}>
                    {finished.tool === 'nslookup'
                      ? finished.ok
                        ? 'Resolved'
                        : 'Lookup failed'
                      : finished.reached
                        ? 'Destination reached'
                        : 'Finished'}
                  </Badge>
                  {finished.sent !== undefined ? (
                    <span className="rounded-full bg-background px-2 py-0.5">
                      sent {finished.sent}
                    </span>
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

              <pre className="max-h-96 overflow-auto rounded-control bg-background p-3 font-mono text-body">
                {visible.map(({ event, text }) => (
                  <div
                    key={`${event.run_id}-${String(event.event)}-${String(event.sequence ?? event.hop ?? '')}-${event.at ?? ''}`}
                  >
                    {text}
                  </div>
                ))}
              </pre>
            </>
          )}

          {runEvents.some((event) => event.event === 'finished') ? (
            <p className="mt-2">
              <Badge tone="up">Finished</Badge>
            </p>
          ) : null}
        </Card>
      ) : null}
    </div>
  )
}
