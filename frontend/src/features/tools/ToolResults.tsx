import type { ReactNode } from 'react'

import { Badge } from '@/components'
import { statusLabel } from '@/features/tools/toolStatus'
import type { DiagnosticJob } from '@/types/diagnostics'
import type { ToolEvent, ToolName } from '@/types/tools'
import { formatLatency, formatTime } from '@/utils/format'

function Status({ status, outcome }: { status?: string | null; outcome?: string }) {
  const label = statusLabel(status, outcome)
  return <Badge tone={label.tone}>{label.label}</Badge>
}

function TableShell({
  caption,
  headings,
  children,
}: {
  caption: string
  headings: readonly string[]
  children: ReactNode
}) {
  return (
    <div className="overflow-x-auto rounded-control border border-border">
      <table className="w-full min-w-[720px] border-collapse text-table">
        <caption className="sr-only">{caption}</caption>
        <thead className="bg-grid-header text-grid-header-text">
          <tr>
            {headings.map((heading) => (
              <th
                key={heading}
                className="border-r border-white/25 px-3 py-2 text-left last:border-r-0"
              >
                {heading}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  )
}

function Cell({ children, mono = false }: { children: ReactNode; mono?: boolean }) {
  return (
    <td className={`border-t border-grid-border px-3 py-1.5 align-top ${mono ? 'font-mono' : ''}`}>
      {children}
    </td>
  )
}

function EmptyRow({ columns, text }: { columns: number; text: string }) {
  return (
    <tr>
      <td colSpan={columns} className="px-3 py-4 text-muted">
        {text}
      </td>
    </tr>
  )
}

function PingTable({ events }: { events: readonly ToolEvent[] }) {
  const rows = events.filter((event) => event.event === 'line')
  return (
    <TableShell
      caption="Ping per-packet results"
      headings={['#', 'Result', 'Responder', 'RTT', 'Status', 'Time']}
    >
      {rows.length === 0 ? (
        <EmptyRow columns={6} text="Waiting for the first packet..." />
      ) : (
        rows.map((event) => (
          <tr key={`${event.run_id}-${String(event.sequence)}`}>
            <Cell>{event.sequence}</Cell>
            <Cell>
              {event.outcome === 'reply'
                ? 'Reply'
                : event.outcome === 'timeout'
                  ? 'Timeout'
                  : 'Error'}
            </Cell>
            <Cell mono>{event.address ?? '-'}</Cell>
            <Cell>{formatLatency(event.rtt_ms ?? null)}</Cell>
            <Cell>
              <Status status={event.status_text} outcome={event.outcome} />
            </Cell>
            <Cell>{event.at ? formatTime(event.at) : '-'}</Cell>
          </tr>
        ))
      )}
    </TableShell>
  )
}

function TracerouteTable({ events }: { events: readonly ToolEvent[] }) {
  const rows = events.filter((event) => event.event === 'hop')
  return (
    <TableShell
      caption="Traceroute hop results"
      headings={['Hop', 'Responder', 'RTT', 'Status', 'Detail']}
    >
      {rows.length === 0 ? (
        <EmptyRow columns={5} text="Waiting for the first hop..." />
      ) : (
        rows.map((event) => (
          <tr key={`${event.run_id}-${String(event.hop)}`}>
            <Cell>{event.hop}</Cell>
            <Cell mono>{event.address ?? '*'}</Cell>
            <Cell>{event.outcome === 'timeout' ? '-' : formatLatency(event.rtt_ms ?? null)}</Cell>
            <Cell>
              <Status status={event.status_text} outcome={event.outcome} />
            </Cell>
            <Cell>
              {event.outcome === 'timeout'
                ? 'No TTL reply (filtered or silent)'
                : event.outcome === 'hop'
                  ? 'Router replied; TTL expired is normal'
                  : (event.error ?? '-')}
            </Cell>
          </tr>
        ))
      )}
    </TableShell>
  )
}

function PathpingTable({ events }: { events: readonly ToolEvent[] }) {
  const rows = events.filter((event) => event.event === 'hop')
  return (
    <TableShell
      caption="Pathping per-hop statistics"
      headings={[
        'Hop',
        'Responder',
        'Sent/Recv',
        'Loss',
        'Min',
        'Avg',
        'Max',
        'Jitter',
        'Status',
        'Note',
      ]}
    >
      {rows.length === 0 ? (
        <EmptyRow columns={10} text="Waiting for the first hop..." />
      ) : (
        rows.map((event) => (
          <tr key={`${event.run_id}-${String(event.hop)}`}>
            <Cell>{event.hop}</Cell>
            <Cell mono>{event.address ?? '*'}</Cell>
            <Cell>{`${String(event.received ?? 0)}/${String(event.sent ?? 0)}`}</Cell>
            <Cell>{`${(event.loss_pct ?? 0).toFixed(1)}%`}</Cell>
            <Cell>{formatLatency(event.min_rtt_ms ?? null)}</Cell>
            <Cell>{formatLatency(event.avg_rtt_ms ?? null)}</Cell>
            <Cell>{formatLatency(event.max_rtt_ms ?? null)}</Cell>
            <Cell>{formatLatency(event.jitter_ms ?? null)}</Cell>
            <Cell>
              <Status status={event.status_text} outcome={event.outcome} />
            </Cell>
            <Cell>
              {event.outcome === 'timeout'
                ? 'No TTL reply'
                : event.outcome === 'hop'
                  ? '-'
                  : (event.detail ?? '-')}
            </Cell>
          </tr>
        ))
      )}
    </TableShell>
  )
}

function NslookupTable({ event }: { event: ToolEvent | undefined }) {
  const addresses = event?.addresses ?? []
  return (
    <TableShell
      caption="NSLookup address results"
      headings={['#', 'Address', 'Query', 'Resolver', 'Lookup time', 'Error']}
    >
      {addresses.length === 0 ? (
        <tr>
          <Cell>-</Cell>
          <Cell>No address returned</Cell>
          <Cell mono>{event?.query ?? '-'}</Cell>
          <Cell>{event?.resolver ?? 'system DNS'}</Cell>
          <Cell>{event?.lookup_ms === undefined ? '-' : `${event.lookup_ms.toFixed(2)} ms`}</Cell>
          <Cell>{event?.error ?? '-'}</Cell>
        </tr>
      ) : (
        addresses.map((address, index) => (
          <tr key={address}>
            <Cell>{index + 1}</Cell>
            <Cell mono>{address}</Cell>
            <Cell mono>{event?.query ?? '-'}</Cell>
            <Cell>{event?.resolver ?? 'system DNS'}</Cell>
            <Cell>{event?.lookup_ms === undefined ? '-' : `${event.lookup_ms.toFixed(2)} ms`}</Cell>
            <Cell>{event?.error ?? '-'}</Cell>
          </tr>
        ))
      )}
    </TableShell>
  )
}

export function ToolResults({
  tool,
  events,
  lookupResult,
}: {
  tool: ToolName | null
  events: readonly ToolEvent[]
  lookupResult: ToolEvent | undefined
}) {
  if (tool === 'ping') return <PingTable events={events} />
  if (tool === 'traceroute') return <TracerouteTable events={events} />
  if (tool === 'pathping') return <PathpingTable events={events} />
  if (tool === 'nslookup') return <NslookupTable event={lookupResult} />
  return <p className="text-body text-muted">Waiting for a tool run...</p>
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null
}

function pathLabel(value: unknown): string {
  if (value === 'clear') return 'Clear'
  if (value === 'path-mtu-found') return 'Path MTU found'
  if (value === 'mtu-blackhole') return 'Possible MTU blackhole'
  if (value === 'icmp-filtered') return 'ICMP filtered'
  if (value === 'unreachable') return 'Unreachable'
  if (value === 'reply') return 'Reply'
  if (value === 'timeout') return 'No reply'
  if (value === 'fragmentation-needed') return 'Fragmentation needed'
  if (value === 'error') return 'Error'
  return typeof value === 'string' ? value : '-'
}

export function PathJobSummary({ job }: { job: DiagnosticJob }) {
  const summary = job.output_summary
  if (!summary) return null

  if (job.tool_type === 'pmtud') {
    const points = Array.isArray(summary.points)
      ? summary.points
          .map(asRecord)
          .filter((point): point is Record<string, unknown> => point !== null)
      : []
    return (
      <div className="mt-3">
        <div className="mb-2 flex flex-wrap gap-2 text-label">
          <Badge
            tone={
              summary.classification === 'clear'
                ? 'up'
                : summary.classification === 'mtu-blackhole'
                  ? 'warning'
                  : 'neutral'
            }
          >
            {pathLabel(summary.classification)}
          </Badge>
          {summary.path_mtu !== null && summary.path_mtu !== undefined ? (
            <span className="rounded-full bg-background px-2 py-0.5">
              Path MTU {String(summary.path_mtu)} bytes
            </span>
          ) : null}
          {summary.blackhole === true ? <Badge tone="warning">Blackhole suspected</Badge> : null}
          {summary.probes !== undefined ? (
            <span className="rounded-full bg-background px-2 py-0.5">
              {String(summary.probes)} probes
            </span>
          ) : null}
        </div>
        <TableShell caption="PMTUD probe results" headings={['Size', 'DF', 'Result', 'RTT']}>
          {points.length === 0 ? (
            <EmptyRow columns={4} text="No MTU probe results." />
          ) : (
            points.map((point, index) => (
              <tr key={`${String(point.size)}-${String(index)}`}>
                <Cell>{String(point.size ?? '-')}</Cell>
                <Cell>{point.df === true ? 'Yes' : 'No'}</Cell>
                <Cell>{pathLabel(point.result)}</Cell>
                <Cell>{typeof point.rtt_ms === 'number' ? formatLatency(point.rtt_ms) : '-'}</Cell>
              </tr>
            ))
          )}
        </TableShell>
      </div>
    )
  }

  if (job.tool_type === 'tcp_probe') {
    return (
      <div className="mt-3">
        <TableShell
          caption="TCP timing result"
          headings={['Port', 'Outcome', 'SYN-to-SYN-ACK', 'Error']}
        >
          <tr>
            <Cell>{String(summary.port ?? '-')}</Cell>
            <Cell>{String(summary.outcome ?? '-')}</Cell>
            <Cell>
              {typeof summary.syn_to_syn_ack_ms === 'number'
                ? formatLatency(summary.syn_to_syn_ack_ms)
                : '-'}
            </Cell>
            <Cell>{String(summary.error ?? '-')}</Cell>
          </tr>
        </TableShell>
      </div>
    )
  }

  return null
}
