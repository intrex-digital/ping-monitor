import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'

import { Badge, Button, Dialog, Input } from '@/components'
import { useNarrowLayout } from '@/lib/useMediaQuery'
import type { Host } from '@/types/host'

import { HostFormDialog } from './HostFormDialog'
import { useDeleteHost, useHosts, useUpdateHost } from './useHosts'

type SortKey = 'name' | 'address' | 'group_name' | 'enabled'
type SortDirection = 'asc' | 'desc'
type Filter = 'all' | 'enabled' | 'paused'

const FILTERS: { value: Filter; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'enabled', label: 'Watching' },
  { value: 'paused', label: 'Paused' },
]

function compare(left: Host, right: Host, key: SortKey): number {
  if (key === 'enabled') {
    return Number(left.enabled) - Number(right.enabled)
  }
  return (left[key] ?? '').toString().localeCompare((right[key] ?? '').toString())
}

export function HostsPage() {
  const hosts = useHosts()
  const deleteHost = useDeleteHost()
  const updateHost = useUpdateHost()
  const isNarrow = useNarrowLayout()

  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState<Filter>('all')
  const [sortKey, setSortKey] = useState<SortKey>('name')
  const [sortDirection, setSortDirection] = useState<SortDirection>('asc')

  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] = useState<Host | null>(null)
  const [removing, setRemoving] = useState<Host | null>(null)

  const visible = useMemo(() => {
    const term = search.trim().toLowerCase()

    const filtered = (hosts.data ?? []).filter((host) => {
      if (filter === 'enabled' && !host.enabled) return false
      if (filter === 'paused' && host.enabled) return false
      if (!term) return true
      return [host.name, host.address, host.group_name ?? '', host.notes ?? '']
        .join(' ')
        .toLowerCase()
        .includes(term)
    })

    return [...filtered].sort((left, right) => {
      const order = compare(left, right, sortKey)
      return sortDirection === 'asc' ? order : -order
    })
  }, [hosts.data, search, filter, sortKey, sortDirection])

  function sortBy(key: SortKey) {
    if (key === sortKey) {
      setSortDirection(sortDirection === 'asc' ? 'desc' : 'asc')
      return
    }
    setSortKey(key)
    setSortDirection('asc')
  }

  function openAdd() {
    setEditing(null)
    setFormOpen(true)
  }

  function openEdit(host: Host) {
    setEditing(host)
    setFormOpen(true)
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-wrap items-end gap-3">
          <div className="w-64">
            <Input
              label="Search hosts"
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </div>
          <div className="flex gap-1" role="group" aria-label="Filter by state">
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
        <div className="flex gap-2">
          <Link
            to="/hosts/import"
            className="inline-flex h-9 items-center rounded-control border border-control-border bg-surface px-3 text-body text-ink hover:bg-background"
          >
            Import
          </Link>
          <Button onClick={openAdd}>Add host</Button>
        </div>
      </div>

      {hosts.isPending ? <p className="text-body text-muted">Loading hosts…</p> : null}

      {hosts.isError ? (
        <div className="flex flex-col items-start gap-3">
          <p className="text-body text-status-down">Could not load the hosts.</p>
          <Button variant="secondary" onClick={() => void hosts.refetch()}>
            Retry
          </Button>
        </div>
      ) : null}

      {hosts.isSuccess && hosts.data.length === 0 ? (
        <div className="flex flex-col items-start gap-3 rounded-card border border-border bg-surface p-6">
          <p className="text-body">No hosts yet. Add one, or import a list.</p>
          <div className="flex gap-2">
            <Button onClick={openAdd}>Add host</Button>
            <Link
              to="/hosts/import"
              className="inline-flex h-9 items-center rounded-control border border-control-border px-3 text-body text-ink hover:bg-background"
            >
              Import
            </Link>
          </div>
        </div>
      ) : null}

      {hosts.isSuccess && hosts.data.length > 0 && visible.length === 0 ? (
        <div className="flex flex-col items-start gap-3 rounded-card border border-border bg-surface p-6">
          <p className="text-body">No hosts match.</p>
          <Button
            variant="secondary"
            onClick={() => {
              setSearch('')
              setFilter('all')
            }}
          >
            Clear filters
          </Button>
        </div>
      ) : null}

      {visible.length > 0 && !isNarrow ? (
        <div className="overflow-x-auto rounded-card border border-border bg-surface">
          <table className="w-full border-collapse text-body">
            <thead>
              <tr>
                {(
                  [
                    ['name', 'Name'],
                    ['address', 'Address'],
                    ['group_name', 'Group'],
                    ['enabled', 'State'],
                  ] as [SortKey, string][]
                ).map(([key, label]) => (
                  <th
                    key={key}
                    scope="col"
                    aria-sort={
                      sortKey === key
                        ? sortDirection === 'asc'
                          ? 'ascending'
                          : 'descending'
                        : 'none'
                    }
                    className="sticky top-0 z-10 bg-surface px-3 text-left text-label font-medium text-muted"
                  >
                    <button
                      type="button"
                      className="inline-flex items-center gap-1 hover:text-ink"
                      onClick={() => sortBy(key)}
                    >
                      {label}
                    </button>
                  </th>
                ))}
                <th scope="col" className="px-3 text-right text-label font-medium text-muted">
                  Actions
                </th>
              </tr>
            </thead>
            <tbody>
              {visible.map((host) => (
                <tr key={host.id} className="h-11 border-b border-border last:border-0">
                  <td className="px-3">{host.name}</td>
                  <td className="px-3 font-mono">{host.address}</td>
                  <td className="px-3 text-muted">{host.group_name ?? '—'}</td>
                  <td className="px-3">
                    <Badge tone={host.enabled ? 'up' : 'paused'}>
                      {host.enabled ? 'Watching' : 'Paused'}
                    </Badge>
                  </td>
                  <td className="px-3">
                    <div className="flex justify-end gap-1">
                      <Button size="touch" variant="ghost" onClick={() => openEdit(host)}>
                        Edit
                      </Button>
                      <Button
                        size="touch"
                        variant="ghost"
                        onClick={() =>
                          void updateHost.mutateAsync({
                            id: host.id,
                            input: { enabled: !host.enabled },
                          })
                        }
                      >
                        {host.enabled ? 'Pause' : 'Resume'}
                      </Button>
                      <Button size="touch" variant="ghost" onClick={() => setRemoving(host)}>
                        Remove
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {/* Under 768px each row becomes a card with the same actions (DESIGN.md). */}
      {visible.length > 0 && isNarrow ? (
        <ul className="flex flex-col gap-2">
          {visible.map((host) => (
            <li key={host.id} className="rounded-card border border-border bg-surface p-3">
              <div className="flex items-center justify-between gap-2">
                <span className="font-medium">{host.name}</span>
                <Badge tone={host.enabled ? 'up' : 'paused'}>
                  {host.enabled ? 'Watching' : 'Paused'}
                </Badge>
              </div>
              <p className="mt-1 font-mono text-label text-muted">{host.address}</p>
              {host.group_name ? (
                <p className="text-label text-muted">Group: {host.group_name}</p>
              ) : null}
              <div className="mt-2 flex flex-wrap gap-1">
                <Button size="touch" variant="ghost" onClick={() => openEdit(host)}>
                  Edit
                </Button>
                <Button
                  size="touch"
                  variant="ghost"
                  onClick={() =>
                    void updateHost.mutateAsync({
                      id: host.id,
                      input: { enabled: !host.enabled },
                    })
                  }
                >
                  {host.enabled ? 'Pause' : 'Resume'}
                </Button>
                <Button size="touch" variant="ghost" onClick={() => setRemoving(host)}>
                  Remove
                </Button>
              </div>
            </li>
          ))}
        </ul>
      ) : null}

      {formOpen ? (
        <HostFormDialog
          key={editing?.id ?? 'new'}
          host={editing}
          onClose={() => setFormOpen(false)}
        />
      ) : null}

      <Dialog
        open={removing !== null}
        title="Remove host"
        onClose={() => setRemoving(null)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setRemoving(null)}>
              Cancel
            </Button>
            <Button
              variant="destructive"
              isLoading={deleteHost.isPending}
              onClick={async () => {
                if (removing !== null) {
                  await deleteHost.mutateAsync(removing.id)
                }
                setRemoving(null)
              }}
            >
              Remove host
            </Button>
          </>
        }
      >
        <p className="text-body">
          Remove {removing?.name} ({removing?.address})? Its results and up/down history go too.
        </p>
      </Dialog>
    </div>
  )
}
