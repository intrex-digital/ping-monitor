import { Pencil, RotateCcw, Trash2 } from 'lucide-react'
import { Link } from 'react-router-dom'

import { useNarrowLayout } from '@/lib/useMediaQuery'
import type { Host } from '@/types/host'
import {
  formatClock,
  formatLatency,
  formatPercent,
  formatStopwatch,
  lossPercent,
} from '@/utils/format'

import type { MonitorRow, MonitorState } from './rows'

interface HostGridProps {
  rows: readonly MonitorRow[]
  snapshotAt: string | null
  /** The hosts screen also offers Edit; the dashboard leaves it out. */
  onEdit?: (host: Host) => void
  onDelete: (host: Host) => void
  onReset: (host: Host) => void
  resettingHostId?: number | null
}

const DOT: Record<MonitorState, string> = {
  up: 'bg-status-up',
  warning: 'bg-status-warning',
  down: 'bg-status-down',
  paused: 'bg-status-paused',
  unknown: 'bg-muted',
}

const STATE_TEXT: Record<MonitorState, string> = {
  up: 'text-status-up',
  warning: 'text-status-warning',
  down: 'text-status-down',
  paused: 'text-status-paused',
  unknown: 'text-muted',
}

const STATE_LABEL: Record<MonitorState, string> = {
  up: 'UP',
  warning: 'UP',
  down: 'DOWN',
  paused: 'PAUSED',
  unknown: 'WAITING',
}

const HEADINGS = [
  '#',
  'Description',
  'Host',
  'Status',
  'Latency',
  'Sent',
  'Received',
  'Loss %',
  'Last 10M Sent',
  'Last 10M Received',
  'Last 10M Loss %',
  'Status Duration',
  'Time',
  'Action',
] as const

const CELL = 'border-r border-grid-border px-2.5 py-1.5 last:border-r-0'
const NUMBER = 'text-right tabular-nums'

function Status({ state }: { state: MonitorState }) {
  return (
    <span
      data-state={state}
      title={state === 'warning' ? 'Replying, but slow or dropping packets' : undefined}
      className={`inline-flex items-center gap-1.5 font-medium ${STATE_TEXT[state]}`}
    >
      <span aria-hidden="true" className={`size-2.5 rounded-full ${DOT[state]}`} />
      {STATE_LABEL[state]}
    </span>
  )
}

function Actions({
  row,
  onEdit,
  onDelete,
  onReset,
  resetting,
}: {
  row: MonitorRow
  onEdit?: (host: Host) => void
  onDelete: (host: Host) => void
  onReset: (host: Host) => void
  resetting: boolean
}) {
  const button =
    'inline-flex items-center gap-1 rounded px-1.5 py-1 text-label text-muted hover:bg-background hover:text-ink disabled:opacity-50'

  return (
    <div className="flex items-center justify-end gap-0.5 whitespace-nowrap">
      {onEdit ? (
        <button
          type="button"
          className={button}
          onClick={() => onEdit(row.host)}
          aria-label={`Edit ${row.host.name}`}
          title="Edit"
        >
          <Pencil aria-hidden="true" className="size-3.5" />
          Edit
        </button>
      ) : null}
      <button
        type="button"
        className={button}
        onClick={() => onDelete(row.host)}
        aria-label={`Delete ${row.host.name}`}
        title="Delete"
      >
        <Trash2 aria-hidden="true" className="size-3.5" />
        Delete
      </button>
      <button
        type="button"
        className={button}
        onClick={() => onReset(row.host)}
        disabled={resetting}
        aria-label={`Reset ${row.host.name}`}
        title="Reset"
      >
        <RotateCcw aria-hidden="true" className="size-3.5" />
        Reset
      </button>
    </div>
  )
}

/** The numbered monitoring table of the reference dashboard, and its card form on a phone. */
export function HostGrid({
  rows,
  snapshotAt,
  onEdit,
  onDelete,
  onReset,
  resettingHostId = null,
}: HostGridProps) {
  const isNarrow = useNarrowLayout()

  if (isNarrow) {
    return (
      <ul className="flex flex-col gap-2">
        {rows.map((row, index) => (
          <li key={row.host.id} className="rounded-card border border-grid-border bg-surface p-3">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <p className="truncate font-medium">
                  <span className="mr-1.5 text-muted">{index + 1}</span>
                  <Link to={`/hosts/${String(row.host.id)}`} className="hover:underline">
                    {row.host.name}
                  </Link>
                </p>
                <p className="truncate font-mono text-label text-muted">{row.host.address}</p>
              </div>
              <Status state={row.state} />
            </div>

            <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-label">
              <div className="flex justify-between gap-2">
                <dt className="text-muted">Latency</dt>
                <dd className="tabular-nums">{formatLatency(row.rttMs)}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-muted">Sent / Received</dt>
                <dd className="tabular-nums">
                  {row.sent} / {row.received}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-muted">Loss</dt>
                <dd className="tabular-nums">
                  {row.loss === null ? '—' : formatPercent(row.loss)}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-muted">Status duration</dt>
                <dd className="tabular-nums">{formatStopwatch(row.durationSeconds)}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-muted">Last 10M</dt>
                <dd className="tabular-nums">
                  {row.sent10m} / {row.received10m}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-muted">Time</dt>
                <dd className="tabular-nums">
                  {snapshotAt === null ? '—' : formatClock(snapshotAt)}
                </dd>
              </div>
            </dl>

            <div className="mt-1 border-t border-grid-border pt-1">
              <Actions
                row={row}
                onEdit={onEdit}
                onDelete={onDelete}
                onReset={onReset}
                resetting={resettingHostId === row.host.id}
              />
            </div>
          </li>
        ))}
      </ul>
    )
  }

  return (
    <div className="overflow-x-auto rounded-card border border-grid-border bg-surface">
      <table className="w-full min-w-[1180px] border-collapse text-body">
        <caption className="sr-only">
          Hosts with their live status, counters, ten-minute statistics and actions
        </caption>
        <thead>
          <tr className="bg-grid-header text-grid-header-text">
            {HEADINGS.map((heading) => (
              <th
                key={heading}
                scope="col"
                className={`border-r border-white/25 px-2.5 py-2 text-left text-label font-semibold last:border-r-0 ${
                  heading === '#' ? 'w-10 text-right' : ''
                }`}
              >
                {heading}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr
              key={row.host.id}
              className="h-10 border-b border-grid-border even:bg-grid-stripe last:border-b-0 hover:bg-grid-hover"
            >
              <td className={`${CELL} text-right text-label text-muted`}>{index + 1}</td>
              <td className={`${CELL} max-w-56`}>
                <Link
                  to={`/hosts/${String(row.host.id)}`}
                  className="block truncate hover:underline"
                  title={row.host.name}
                >
                  {row.host.name}
                </Link>
              </td>
              <td className={`${CELL} max-w-48 truncate font-mono`} title={row.host.address}>
                {row.host.address}
              </td>
              <td className={CELL}>
                <Status state={row.state} />
              </td>
              <td className={`${CELL} ${NUMBER}`}>{formatLatency(row.rttMs)}</td>
              <td className={`${CELL} ${NUMBER}`}>{row.sent}</td>
              <td className={`${CELL} ${NUMBER}`}>{row.received}</td>
              <td className={`${CELL} ${NUMBER}`}>
                {row.loss === null ? '—' : formatPercent(row.loss)}
              </td>
              <td className={`${CELL} ${NUMBER}`}>{row.sent10m}</td>
              <td className={`${CELL} ${NUMBER}`}>{row.received10m}</td>
              <td className={`${CELL} ${NUMBER}`}>
                {row.sent10m === 0
                  ? '—'
                  : formatPercent(lossPercent(row.sent10m, row.received10m) ?? 0)}
              </td>
              <td className={`${CELL} ${NUMBER}`}>{formatStopwatch(row.durationSeconds)}</td>
              <td className={`${CELL} ${NUMBER}`}>
                {snapshotAt === null ? '—' : formatClock(snapshotAt)}
              </td>
              <td className={`${CELL} w-px`}>
                <Actions
                  row={row}
                  onEdit={onEdit}
                  onDelete={onDelete}
                  onReset={onReset}
                  resetting={resettingHostId === row.host.id}
                />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
