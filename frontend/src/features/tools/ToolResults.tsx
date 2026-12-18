import type { ReactNode } from 'react'

import { Badge } from '@/components'
import { statusLabel } from '@/features/tools/toolStatus'
import type { DiagnosticJob } from '@/types/diagnostics'
import type { MxRecord, ToolEvent, ToolName } from '@/types/tools'
import { formatLatency, formatTime } from '@/utils/format'
import { BgpRouteViewsTable } from './BgpRouteViewsTable'
import { AsnLookupTable } from './AsnLookupTable'
import { HeNetGraphTable } from './HeNetGraphTable'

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

function MacLookupTable({ event }: { event: ToolEvent | undefined }) {
  const assignment =
    event?.prefix === null || event?.prefix === undefined
      ? '-'
      : `${event.prefix} (${event.registry ?? '-'}, ${event.bits ?? '-'} bits)`
  return (
    <TableShell caption="MAC vendor lookup" headings={['Input', 'Vendor', 'Assignment', 'Note']}>
      <tr>
        <Cell mono>{event?.address ?? '-'}</Cell>
        <Cell>{event?.vendor ?? '-'}</Cell>
        <Cell mono>{assignment}</Cell>
        <Cell>{event?.detail ?? event?.error ?? 'Waiting for the lookup...'}</Cell>
      </tr>
    </TableShell>
  )
}

function MxLookupTable({ event }: { event: ToolEvent | undefined }) {
  const records: readonly MxRecord[] = event?.records ?? []
  return (
    <TableShell
      caption="DNS MX records"
      headings={['#', 'Preference', 'Mail exchanger', 'TTL']}
    >
      {records.length === 0 ? (
        <EmptyRow columns={4} text={event?.error ?? event?.detail ?? 'Waiting for the lookup...'} />
      ) : (
        records.map((record, index) => (
          <tr key={`${String(record.preference)}-${record.exchange}`}>
            <Cell>{index + 1}</Cell>
            <Cell>{record.preference}</Cell>
            <Cell mono>{record.exchange}</Cell>
            <Cell>{record.ttl} s</Cell>
          </tr>
        ))
      )}
    </TableShell>
  )
}

function SntpLookupTable({ event }: { event: ToolEvent | undefined }) {
  const rows: readonly (readonly [string, string])[] = [
    ['Server', event?.address ?? '-'],
    ['Stratum', event?.stratum === null || event?.stratum === undefined ? '-' : String(event.stratum)],
    ['Reference', event?.reference ?? '-'],
    ['Offset', event?.offset_ms === null || event?.offset_ms === undefined ? '-' : `${event.offset_ms.toFixed(3)} ms`],
    ['Delay', event?.delay_ms === null || event?.delay_ms === undefined ? '-' : `${event.delay_ms.toFixed(3)} ms`],
    ['Server time', event?.server_time ?? '-'],
    ['Note', event?.error ?? event?.detail ?? 'Read-only; the clock was not changed'],
  ]
  return (
    <TableShell caption="SNTP time check" headings={['Field', 'Value']}>
      {rows.map(([label, value]) => (
        <tr key={label}>
          <Cell>{label}</Cell>
          <Cell mono={label === 'Server' || label === 'Reference'}>{value}</Cell>
        </tr>
      ))}
    </TableShell>
  )
}

function IpLookupTable({ event }: { event: ToolEvent | undefined }) {
  const country = event?.country
  const city = event?.city
  const isp = event?.isp
  const classification = event?.classification ?? 'unknown'
  const detail = event?.detail ?? 'No geolocation data available'
  return (
    <TableShell caption="IP lookup results" headings={['Address', 'Country', 'City', 'ISP', 'Classification', 'Detail']}>
      <tr>
        <Cell mono>{event?.address ?? '-'}</Cell>
        <Cell>{country ?? '-'}</Cell>
        <Cell>{city ?? '-'}</Cell>
        <Cell>{isp ?? '-'}</Cell>
        <Cell>{classification}</Cell>
        <Cell>{detail}</Cell>
      </tr>
    </TableShell>
  )
}

function AsnLookupTable({ event }: { event: ToolEvent | undefined }) {
  const classification = event?.classification ?? 'unknown'
  const origin = event?.origin
  const descr = event?.descr
  const country = event?.country
  const holders: readonly string[] = event?.holders ?? []
  return (
    <TableShell caption="ASN lookup results" headings={['ASN', 'Classification', 'Origin', 'Description', 'Country', 'Holders']}>
      <tr>
        <Cell mono>{event?.address ?? '-'}</Cell>
        <Cell>{classification}</Cell>
        <Cell>{origin ?? '-'}</Cell>
        <Cell>{descr ?? '-'}</Cell>
        <Cell>{country ?? '-'}</Cell>
        <Cell>{holders.length > 0 ? holders.join(', ') : '-'}</Cell>
      </tr>
    </TableShell>
  )
}

function HeNetGraphTable({ event }: { event: ToolEvent | undefined }) {
  const heNetUrl = event?.he_net_url ?? '-'
  const linkType = event?.link_type ?? '-'
  return (
    <TableShell caption="HE.Net graph link" headings={['Target', 'HE.Net link', 'Link type']}>
      <tr>
        <Cell mono>{event?.address ?? '-'}</Cell>
        <Cell>{heNetUrl}</Cell>
        <Cell>{linkType}</Cell>
      </tr>
    </TableShell>
  )
}

function WhoisTable({ event }: { event: ToolEvent | undefined }) {
  const domain = event?.domain
  const tld = event?.tld
  const classification = event?.classification ?? 'unknown'
  const registrar = event?.registrar
  const creation_date = event?.creation_date
  const expiration_date = event?.expiration_date
  const name_servers = event?.name_servers ?? []
  const detail = event?.detail ?? 'WHOIS data available'
  return (
    <TableShell caption="WHOIS results" headings={['Domain', 'TLD', 'Classification', 'Registrar', 'Creation date', 'Expiration date', 'Name servers', 'Detail']}>
      <tr>
        <Cell mono>{domain ?? '-'}</Cell>
        <Cell>{tld ?? '-'}</Cell>
        <Cell>{classification}</Cell>
        <Cell>{registrar ?? '-'}</Cell>
        <Cell>{creation_date ?? '-'}</Cell>
        <Cell>{expiration_date ?? '-'}</Cell>
        <Cell>{name_servers.length > 0 ? name_servers.join(', ') : '-'}</Cell>
        <Cell>{detail}</Cell>
      </tr>
    </TableShell>
  )
}

function PortScanTable({ event }: { event: ToolEvent | undefined }) {
  const counts: Record<string, number> = { open: 0, closed: 0, filtered: 0 }
  if (event) {
    // The "finished" event has the aggregate counts; the "result" event has per-port rows
    const finished = event?.event === 'finished' ? event : undefined
    if (finished && finished.open !== undefined) {
      counts.open = finished.open!
      counts.closed = finished.closed!
      counts.filtered = finished.filtered!
    } else if (event?.rows) {
      for (const row of event.rows) {
        // row is {port: number, state: string, rtt_ms: number | null, detail: string}
        const state = (row as any)?.state
        if (state && counts.hasOwnProperty(state)) {
          counts[state]++
        }
      }
    }
  }
  const rowsData: readonly (readonly [string, string])[] = [
    ['Total scanned', String(event?.scanned! ?? '-')],
    ['Open', String(counts.open ?? 0)],
    ['Closed', String(counts.closed ?? 0)],
    ['Filtered', String(counts.filtered ?? 0)],
    ['Detail', event?.detail ?? '-'],
  ]
  return (
    <TableShell caption="Port scan results" headings={['Field', 'Value']}>
      {rowsData.map(([label, value]) => (
        <tr key={label}>
          <Cell>{label}</Cell>
          <Cell mono>{value}</Cell>
        </tr>
      ))}
    </TableShell>
  )
}

export function ToolResults({
  tool,
  events,
  lookupResult,
  macResult,
  mxResult,
  sntpResult,
  portResult,
  ipResult,
  whoisResult,
  bgpResult,
  asnResult,
  heNetResult,
}: {
  tool: ToolName | null
  events: readonly ToolEvent[]
  lookupResult: ToolEvent | undefined
  macResult?: ToolEvent | undefined
  mxResult?: ToolEvent | undefined
  sntpResult?: ToolEvent | undefined
  portResult?: ToolEvent | undefined
  ipResult?: ToolEvent | undefined
  whoisResult?: ToolEvent | undefined
  bgpResult?: ToolEvent | undefined
  asnResult?: ToolEvent | undefined
  heNetResult?: ToolEvent | undefined
}) {
  if (tool === 'ping') return <PingTable events={events} />
  if (tool === 'traceroute') return <TracerouteTable events={events} />
  if (tool === 'pathping') return <PathpingTable events={events} />
  if (tool === 'nslookup') return <NslookupTable event={lookupResult} />
  if (tool === 'mac_lookup') return <MacLookupTable event={macResult} />
  if (tool === 'mx_lookup') return <MxLookupTable event={mxResult} />
  if (tool === 'sntp_lookup') return <SntpLookupTable event={sntpResult} />
  if (tool === 'port_scan') return <PortScanTable event={portResult} />
  if (tool === 'ip_lookup') return <IpLookupTable event={ipResult} />
  if (tool === 'whois') return <WhoisTable event={whoisResult} />
  if (tool === 'bgp_route_views') return <BgpRouteViewsTable event={bgpResult} />
  if (tool === 'asn_lookup') return <AsnLookupTable event={asnResult} />
  if (tool === 'he_net_graph') return <HeNetGraphTable event={heNetResult} />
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
            {summary.classification}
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