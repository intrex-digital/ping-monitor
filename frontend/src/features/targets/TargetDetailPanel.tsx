import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { Badge, Card, QueryErrors } from '@/components'
import { Link } from 'react-router-dom'
import { useIncidents } from '@/features/alerts/useAlerts'
import { ServiceChecksPanel } from '@/features/targets/ServiceChecksPanel'
import { useTargetSamples, useTargetSeries } from '@/features/targets/useTargets'
import type { StatisticsRange } from '@/types/monitoring'
import type { TargetSummary } from '@/types/target'
import { formatShortTime } from '@/utils/format'

const RANGES = [
  { value: '1h', label: '1 hour' },
  { value: '24h', label: '24 hours' },
  { value: '7d', label: '7 days' },
] as const

function stateWord(target: TargetSummary): string {
  if (!target.enabled) return 'Paused'
  if (target.state === null) return 'Unknown'
  return target.state.health_state.charAt(0).toUpperCase() + target.state.health_state.slice(1)
}

function stateTone(target: TargetSummary): 'up' | 'down' | 'warning' | 'paused' | 'neutral' {
  if (!target.enabled) return 'paused'
  const state = target.state?.health_state
  if (state === 'down') return 'down'
  if (state === 'degraded') return 'warning'
  return state === 'up' ? 'up' : 'neutral'
}

/** Target detail: rollup chart, raw samples and active incidents. */
export function TargetDetailPanel({
  target,
  range,
  onRange,
}: {
  target: TargetSummary
  range: StatisticsRange
  onRange: (range: StatisticsRange) => void
}) {
  const series = useTargetSeries(target.id, range, range === '7d' ? '1h' : '1m')
  const samples = useTargetSamples(target.id, 100)
  const incidents = useIncidents({ targetId: target.id, state: 'firing', limit: 20 })

  const points = (series.data?.points ?? []).map((point) => ({
    at: formatShortTime(point.bucket_start),
    rtt: point.rtt_avg_us === null ? null : point.rtt_avg_us / 1000,
    p95: point.rtt_p95_us === null ? null : point.rtt_p95_us / 1000,
  }))
  const state = target.state

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <Badge tone={stateTone(target)}>{stateWord(target)}</Badge>
        <span className="text-label text-muted">
          {target.protocol.toUpperCase()}
          {target.port === null ? '' : ` :${String(target.port)}`} | every{' '}
          {(target.interval_ms / 1000).toFixed(1)} s | timeout {target.timeout_ms} ms
        </span>
        {state !== null ? (
          <span className="text-label text-muted">Since {formatShortTime(state.state_since)}</span>
        ) : null}
        <Link
          to={`/tools?tool=${target.protocol === 'icmp' ? 'ping' : 'port_scan'}&target=${encodeURIComponent(target.host_or_ip)}${target.protocol === 'tcp' && target.port ? `&ports=${target.port}` : ''}`}
          className="inline-flex h-8 items-center rounded-control border border-border px-2.5 text-label font-medium text-primary hover:bg-background"
        >
          Run diagnostics
        </Link>
      </div>

      <QueryErrors
        items={[
          {
            resource: 'latency series',
            isError: series.isError,
            error: series.error,
            onRetry: () => void series.refetch(),
          },
          {
            resource: 'raw samples',
            isError: samples.isError,
            error: samples.error,
            onRetry: () => void samples.refetch(),
          },
          {
            resource: 'active incidents',
            isError: incidents.isError,
            error: incidents.error,
            onRetry: () => void incidents.refetch(),
          },
        ]}
      />

      <div className="flex gap-1" role="group" aria-label="Time range">
        {RANGES.map((option) => (
          <button
            key={option.value}
            type="button"
            className={`h-8 rounded-control px-2.5 text-label ${
              range === option.value
                ? 'bg-primary text-on-primary'
                : 'border border-border bg-surface text-ink'
            }`}
            onClick={() => onRange(option.value)}
          >
            {option.label}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Card>
          <p className="text-label text-muted">Last RTT</p>
          <p className="text-section-title tabular-nums">
            {state?.last_rtt_us === null || state?.last_rtt_us === undefined
              ? '-'
              : `${(state.last_rtt_us / 1000).toFixed(0)} ms`}
          </p>
        </Card>
        <Card>
          <p className="text-label text-muted">Loss (10m)</p>
          <p className="text-section-title tabular-nums">
            {target.loss_10m === null ? '-' : `${target.loss_10m.toFixed(1)} %`}
          </p>
        </Card>
        <Card>
          <p className="text-label text-muted">Loss streak</p>
          <p className="text-section-title tabular-nums">{state?.current_loss_streak ?? 0}</p>
        </Card>
        <Card>
          <p className="text-label text-muted">Flaps (1h)</p>
          <p className="text-section-title tabular-nums">{state?.flap_count_1h ?? 0}</p>
        </Card>
      </div>

      <Card>
        <p className="mb-2 text-section-title">Latency</p>
        {series.isPending ? <p className="text-body text-muted">Loading series...</p> : null}
        {series.isSuccess && points.length === 0 ? (
          <p className="text-body text-muted">No rollups in this range yet.</p>
        ) : null}
        {points.length > 0 ? (
          <ResponsiveContainer width="100%" height={220}>
            <LineChart data={points}>
              <CartesianGrid stroke="var(--color-border)" strokeDasharray="3 3" />
              <XAxis dataKey="at" tick={{ fontSize: 11 }} interval="preserveStartEnd" />
              <YAxis tick={{ fontSize: 11 }} width={52} unit=" ms" />
              <Tooltip />
              <Line
                type="monotone"
                dataKey="rtt"
                name="Average"
                stroke="var(--color-accent)"
                dot={false}
                isAnimationActive={false}
              />
              <Line
                type="monotone"
                dataKey="p95"
                name="p95"
                stroke="var(--color-status-warning)"
                dot={false}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        ) : null}
      </Card>

      <Card>
        <p className="mb-2 text-section-title">Active incidents</p>
        {incidents.isSuccess && incidents.data.length === 0 ? (
          <p className="text-body text-muted">No firing incidents.</p>
        ) : null}
        {incidents.isSuccess && incidents.data.length > 0 ? (
          <ul className="flex flex-col gap-2 text-body">
            {incidents.data.map((incident) => (
              <li key={incident.id} className="flex flex-wrap items-center gap-2">
                <Badge tone={incident.severity === 'critical' ? 'down' : 'warning'}>
                  {incident.severity}
                </Badge>
                <span>{incident.rule_name}</span>
                {incident.suppressed ? <Badge tone="neutral">suppressed</Badge> : null}
                <span className="text-label text-muted">
                  since {formatShortTime(incident.opened_at)}
                </span>
              </li>
            ))}
          </ul>
        ) : null}
      </Card>

      <Card>
        <p className="mb-2 text-section-title">Raw samples</p>
        {samples.isSuccess && samples.data.length === 0 ? (
          <p className="text-body text-muted">No raw samples in the retained window.</p>
        ) : null}
        {samples.isSuccess && samples.data.length > 0 ? (
          <div className="max-h-64 overflow-auto">
            <table className="w-full border-collapse text-label">
              <thead>
                <tr>
                  {['Time', 'Status', 'RTT', 'DNS', 'Error'].map((heading) => (
                    <th key={heading} className="px-2 py-1 text-left text-muted">
                      {heading}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {samples.data.map((sample, index) => (
                  <tr key={`${sample.ts}-${String(index)}`} className="border-t border-border">
                    <td className="px-2 py-1 tabular-nums">{formatShortTime(sample.ts)}</td>
                    <td className="px-2 py-1">{sample.status === 0 ? 'OK' : 'FAIL'}</td>
                    <td className="px-2 py-1 tabular-nums">
                      {sample.rtt_us === null ? '-' : `${(sample.rtt_us / 1000).toFixed(1)} ms`}
                    </td>
                    <td className="px-2 py-1 tabular-nums">
                      {sample.dns_lookup_us === null
                        ? '-'
                        : `${(sample.dns_lookup_us / 1000).toFixed(1)} ms`}
                    </td>
                    <td className="max-w-48 truncate px-2 py-1 text-muted">
                      {sample.error_detail ?? '-'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </Card>

      <ServiceChecksPanel
        targetId={target.id}
        host={target.host_or_ip}
        protocol={target.protocol}
        port={target.port}
      />
    </div>
  )
}
