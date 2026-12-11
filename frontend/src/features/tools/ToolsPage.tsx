import { useMemo, useState } from 'react'
import type { FormEvent } from 'react'

import { AppLayout } from '@/app/AppLayout'
import { Badge, Button, Card, Input } from '@/components'
import { useLiveStatus } from '@/features/live/useLiveStatus'
import { ApiError } from '@/services/api'
import { startPing, startTraceroute } from '@/services/tools'
import type { ToolEvent } from '@/types/tools'
import { formatLatency } from '@/utils/format'

type Filter = 'all' | 'replies' | 'failures'

const FILTERS: { value: Filter; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'replies', label: 'Replies' },
  { value: 'failures', label: 'Failures' },
]

function isReply(event: ToolEvent): boolean {
  return event.outcome === 'reply' || event.outcome === 'hop'
}

/** One line of output, in words a person reads rather than a raw event. */
function describe(event: ToolEvent): string {
  if (event.event === 'started') {
    return `Starting ${event.tool} to ${event.address ?? ''}`
  }
  if (event.event === 'finished') {
    return event.tool === 'traceroute'
      ? event.reached === true
        ? 'Finished: the destination answered'
        : 'Finished: the destination did not answer'
      : 'Finished'
  }
  if (event.event === 'failed') {
    return `Stopped: ${event.error ?? 'the tool failed'}`
  }

  if (event.tool === 'traceroute') {
    const address = event.address ?? '*'
    const latency = event.outcome === 'timeout' ? 'timed out' : formatLatency(event.rtt_ms ?? null)
    return `${String(event.hop).padStart(2, ' ')}  ${address.padEnd(16, ' ')}  ${latency}`
  }

  const sequence = String(event.sequence ?? '?').padStart(2, ' ')
  if (event.outcome === 'reply') {
    return `${sequence}  reply  ${formatLatency(event.rtt_ms ?? null)}`
  }
  if (event.outcome === 'timeout') {
    return `${sequence}  timeout`
  }
  return `${sequence}  error  ${event.error ?? ''}`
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

  async function run(kind: 'ping' | 'traceroute') {
    setError(null)
    setIsStarting(true)

    try {
      const started =
        kind === 'ping'
          ? await startPing(address.trim(), Number(count))
          : await startTraceroute(address.trim())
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
    <AppLayout title="Tools">
      <div className="flex max-w-3xl flex-col gap-4">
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
              <pre className="max-h-96 overflow-auto rounded-control bg-background p-3 font-mono text-body">
                {visible.map(({ event, text }) => (
                  <div
                    key={`${event.run_id}-${String(event.event)}-${String(event.sequence ?? event.hop ?? '')}`}
                  >
                    {text}
                  </div>
                ))}
              </pre>
            )}

            {runEvents.some((event) => event.event === 'finished') ? (
              <p className="mt-2">
                <Badge tone="up">Finished</Badge>
              </p>
            ) : null}
          </Card>
        ) : null}
      </div>
    </AppLayout>
  )
}
