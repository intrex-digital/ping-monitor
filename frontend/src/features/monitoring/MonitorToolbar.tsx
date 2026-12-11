import { Download, FolderOpen, Plus, RotateCcw, Search } from 'lucide-react'
import { Link } from 'react-router-dom'

import { EXPORT_FILE_URL } from '@/services/hosts'

interface MonitorToolbarProps {
  search: string
  onSearch: (value: string) => void
  onAdd: () => void
  addLabel?: string
  onResetAll: () => void
  resettingAll?: boolean
}

const secondary =
  'inline-flex h-9 items-center justify-center gap-2 rounded-control border border-control-border ' +
  'bg-surface px-3 text-body text-ink hover:bg-background disabled:cursor-not-allowed ' +
  'disabled:opacity-50'

/** The search field and the four actions above the monitoring grid. */
export function MonitorToolbar({
  search,
  onSearch,
  onAdd,
  addLabel = 'Add Host',
  onResetAll,
  resettingAll = false,
}: MonitorToolbarProps) {
  return (
    <div className="flex flex-col gap-2">
      <label className="relative block">
        <span className="sr-only">Search by host or description</span>
        <Search
          aria-hidden="true"
          className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted"
        />
        <input
          type="search"
          value={search}
          onChange={(event) => onSearch(event.target.value)}
          placeholder="Search by host or description..."
          className="h-10 w-full rounded-control border border-control-border bg-surface pl-9 pr-3 text-body text-ink placeholder:text-muted"
        />
      </label>

      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={onAdd}
          className="inline-flex h-9 items-center justify-center gap-2 rounded-control bg-primary px-4 text-body font-medium text-white hover:bg-primary-hover"
        >
          <Plus aria-hidden="true" className="size-4" />
          {addLabel}
        </button>
        <Link to="/hosts/import" className={secondary}>
          <FolderOpen aria-hidden="true" className="size-4" />
          Import
        </Link>
        <a href={EXPORT_FILE_URL} download className={secondary}>
          <Download aria-hidden="true" className="size-4" />
          Export
        </a>
        <button type="button" onClick={onResetAll} disabled={resettingAll} className={secondary}>
          <RotateCcw aria-hidden="true" className="size-4" />
          {resettingAll ? 'Resettingâ€¦' : 'Reset All Ping Stats'}
        </button>
      </div>
    </div>
  )
}
