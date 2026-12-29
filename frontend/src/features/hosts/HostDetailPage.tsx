import { useState } from 'react'
import {
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { Badge, Button, Card } from '@/components'
import { Link } from 'react-router-dom'
import { useHosts } from '@/features/hosts/useHosts'
import { useLiveStatus } from '@/features/live/useLiveStatus'
import { TargetDetailPanel } from '@/features/targets/TargetDetailPanel'
import { useTargets } from '@/features/targets/useTargets'
import type { StatisticsRange } from '@/types/monitoring'
import {
  formatDuration,
  formatLatency,
  formatPercent,
  formatShortTime,
  formatTime,
} from '@/utils/format'

import { useEvents, useStatistics } from '../history/useHistory'

const RANGES: { value: StatisticsRange; label: string }[] = [
  { value: '1h', label: '1 hour' },
  { value: '24h', label: '24 hours' },
  { value: '7d', label: '7 days' },
]

interface ChartPoint {
  at: string
  rtt: number | null
  failure: number | null
}

export function HostDetailPage({ hostId }: { hostId: number }) {
  const [range, setRange] = useState<StatisticsRange>('24h')

  const hosts = useHosts()
  const targets = useTargets()
  const statistics = useStatistics(hostId, range)
  const events = useEvents({ hostId, limit: 20 })
  const { snapshot } = useLiveStatus()

  const host = hosts.data?.find((candidate) => candidate.id === hostId)
  const target =
    host?.target_id == null
      ? undefined
      : targets.data?.find((candidate) => candidate.id === host.target_id)
  const live = snapshot?.hosts.find((status) => status.host_id === hostId)
  const state =
    host !== undefined && !host.enabled
      ? 'paused'
      : (live?.state ?? target?.state?.health_state ?? null)
  const tone =
    state === 'down'
      ? 'down'
      : state === 'paused'
        ? 'paused'
        : state === 'degraded'
          ? 'warning'
          : state === 'up'
            ? 'up'
            : 'neutral'
  const word = state === null ? 'Unknown' : state.charAt(0).toUpperCase() + state.slice(1)

  const points: ChartPoint[] = (statistics.data?.latency ?? []).map((point) => ({
    at: formatShortTime(point.sent_at),
    rtt: point.outcome === 'reply' ? point.rtt_ms : null,
    // A failed ping is drawn as a marker on the axis, with a gap in the line above it.
    failure: point.outcome === 'reply' ? null : 0,
  }))

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <span className="font-mono text-body text-muted">{host?.address ?? '-'}</span>
          {state !== null ? <Badge tone={tone}>{word}</Badge> : null}
          {live?.rtt_ms !== null && live?.rtt_ms !== undefined ? (
            <span className="text-label tabular-nums text-muted">{formatLatency(live.rtt_ms)}</span>
          ) : null}
        </div>
        <div className="flex flex-wrap gap-1" role="group" aria-label="Host actions">
          {host ? (
            <Link
              to={`/tools?tool=${host.protocol === 'icmp' ? 'ping' : 'port_scan'}&target=${encodeURIComponent(host.address)}${host.protocol === 'tcp' && host.port ? `&ports=${host.port}` : ''}`}
              className="inline-flex h-8 items-center rounded-control border border-border px-2.5 text-label font-medium text-primary hover:bg-background"
            >
              Run diagnostics
            </Link>
          ) : null}
          {RANGES.map((option) => (
            <Button
              key={option.value}
              size="touch"
              variant={range === option.value ? 'primary' : 'secondary'}
              aria-pressed={range === option.value}
              onClick={() => setRange(option.value)}
            >
              {option.label}
            </Button>
          ))}
        </div>
      </div>

      {statistics.isPending ? <p className="text-body text-muted">Loading statistics...</p> : null}

      {statistics.isError ? (
        <div className="flex flex-col items-start gap-3">
          <p className="text-body text-status-down">Could not load the statistics.</p>
          <Button variant="secondary" onClick={() => void statistics.refetch()}>
            Retry
          </Button>
        </div>
      ) : null}

      {statistics.data ? (
        <>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 lg:grid-cols-7">
            {[
              ['Sent', String(statistics.data.sent)],
              ['Received', String(statistics.data.received)],
              ['Success', formatPercent(statistics.data.success_percent)],
              ['Loss', formatPercent(statistics.data.loss_percent)],
              ['Min', formatLatency(statistics.data.min_rtt_ms)],
              ['Average', formatLatency(statistics.data.avg_rtt_ms)],
              ['Max', formatLatency(statistics.data.max_rtt_ms)],
            ].map(([label, value]) => (
              <Card key={label}>
                <p className="text-label font-medium text-muted">{label}</p>
                <p className="text-section-title tabular-nums">{value}</p>
              </Card>
            ))}
          </div>

          <Card>
            <p className="mb-2 text-section-title">Legacy latency history</p>
            {points.length === 0 ? (
              <p className="text-body text-muted">
                No results in this window yet. The engine writes once a second.
              </p>
            ) : (
              <ResponsiveContainer width="100%" height={240}>
                <ComposedChart data={points} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
                  <CartesianGrid stroke="var(--color-border)" strokeDasharray="3 3" />
                  <XAxis dataKey="at" tick={{ fontSize: 11 }} interval="preserveStartEnd" />
                  <YAxis tick={{ fontSize: 11 }} width={56} unit=" ms" />
                  <Tooltip />
                  <Line
                    type="monotone"
                    dataKey="rtt"
                    name="Latency"
                    stroke="var(--color-accent)"
                    strokeWidth={2}
                    dot={false}
                    connectNulls={false}
                    isAnimationActive={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="failure"
                    name="No reply"
                    stroke="none"
                    dot={{ r: 3, fill: 'var(--color-status-down)' }}
                    isAnimationActive={false}
                  />
                </ComposedChart>
              </ResponsiveContainer>
            )}
          </Card>
        </>
      ) : null}

      <Card>
        <p className="mb-3 text-section-title">Current target telemetry</p>
        {targets.isPending ? <p className="text-body text-muted">Loading target...</p> : null}
        {targets.isError ? (
          <p className="text-body text-status-down">Could not load target telemetry.</p>
        ) : null}
        {targets.isSuccess && target === undefined ? (
          <p className="text-body text-muted">This host has no linked target.</p>
        ) : null}
        {target ? <TargetDetailPanel target={target} range={range} onRange={setRange} /> : null}
      </Card>

      <Card>
        <p className="mb-2 text-section-title">Outage history</p>
        {events.isPending ? <p className="text-body text-muted">Loading...</p> : null}
        {events.isSuccess && events.data.length === 0 ? (
          <p className="text-body text-muted">This host has not gone down.</p>
        ) : null}
        {events.isSuccess && events.data.length > 0 ? (
          <table className="w-full border-collapse text-body">
            <thead>
              <tr>
                {['Went down', 'Recovered', 'Duration'].map((heading) => (
                  <th
                    key={heading}
                    scope="col"
                    className="px-2 text-left text-label font-medium text-muted"
                  >
                    {heading}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {events.data.map((event) => (
                <tr key={event.id} className="h-11 border-b border-border last:border-0">
                  <td className="px-2">{formatTime(event.down_at)}</td>
                  <td className="px-2">
                    {event.up_at === null ? (
                      <Badge tone="down">Still down</Badge>
                    ) : (
                      formatTime(event.up_at)
                    )}
                  </td>
                  <td className="px-2 tabular-nums">{formatDuration(event.duration_seconds)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : null}
      </Card>
    </div>
  )
}
