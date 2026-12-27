import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { AppLayout } from '@/app/AppLayout'
import { Button, Card } from '@/components'
import { useTargets } from '@/features/targets/useTargets'
import type { TargetInput } from '@/types/target'
import {
  bulkCreateTargets,
  bulkTargets,
  createGroup,
  createSite,
  deleteGroup,
  deleteSite,
  downloadTargetExport,
  fetchGroups,
  fetchMemberships,
  fetchSites,
} from '@/services/inventory'

const INPUT = 'h-9 rounded-control border border-control-border bg-surface px-3 text-body'

function isTargetInputArray(value: unknown): value is TargetInput[] {
  return (
    Array.isArray(value) &&
    value.every(
      (target: unknown) =>
        typeof target === 'object' &&
        target !== null &&
        'name' in target &&
        typeof target.name === 'string' &&
        'host_or_ip' in target &&
        typeof target.host_or_ip === 'string',
    )
  )
}

function saveDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

export function InventoryPage() {
  const queryClient = useQueryClient()
  const targets = useTargets()
  const groups = useQuery({ queryKey: ['inventory-groups'], queryFn: fetchGroups })
  const sites = useQuery({ queryKey: ['inventory-sites'], queryFn: fetchSites })
  const memberships = useQuery({
    queryKey: ['inventory-memberships'],
    queryFn: fetchMemberships,
  })
  const [selected, setSelected] = useState<number[]>([])
  const [groupName, setGroupName] = useState('')
  const [groupParent, setGroupParent] = useState('')
  const [siteName, setSiteName] = useState('')
  const [siteParent, setSiteParent] = useState('')
  const [selectedGroup, setSelectedGroup] = useState('')
  const [selectedSite, setSelectedSite] = useState('')
  const [bulkJson, setBulkJson] = useState('')
  const [error, setError] = useState<string | null>(null)

  const invalidateInventory = () => {
    void queryClient.invalidateQueries({ queryKey: ['targets'] })
    void queryClient.invalidateQueries({ queryKey: ['inventory-groups'] })
    void queryClient.invalidateQueries({ queryKey: ['inventory-sites'] })
    void queryClient.invalidateQueries({ queryKey: ['inventory-memberships'] })
  }
  const mutationOptions = {
    onSuccess: () => {
      setError(null)
      invalidateInventory()
    },
    onError: (cause: Error) => setError(cause.message),
  }
  const createGroupMutation = useMutation({ mutationFn: createGroup, ...mutationOptions })
  const createSiteMutation = useMutation({ mutationFn: createSite, ...mutationOptions })
  const deleteGroupMutation = useMutation({ mutationFn: deleteGroup, ...mutationOptions })
  const deleteSiteMutation = useMutation({ mutationFn: deleteSite, ...mutationOptions })
  const bulkMutation = useMutation({
    mutationFn: bulkTargets,
    ...mutationOptions,
    onSuccess: (result) => {
      mutationOptions.onSuccess()
      setSelected([])
      setError(`${result.affected} target${result.affected === 1 ? '' : 's'} updated.`)
    },
  })
  const createBulkMutation = useMutation({
    mutationFn: bulkCreateTargets,
    ...mutationOptions,
    onSuccess: (result) => {
      mutationOptions.onSuccess()
      setBulkJson('')
      setError(`${result.affected} targets created.`)
    },
  })

  const targetRows = targets.data ?? []
  const selectedSet = useMemo(() => new Set(selected), [selected])
  const membershipsByTarget = useMemo(() => {
    const names = new Map((groups.data ?? []).map((group) => [group.id, group.name]))
    const result = new Map<number, string[]>()
    for (const membership of memberships.data ?? []) {
      const name = names.get(membership.group_id)
      if (name !== undefined) {
        result.set(membership.target_id, [...(result.get(membership.target_id) ?? []), name])
      }
    }
    return result
  }, [groups.data, memberships.data])

  function toggleTarget(id: number) {
    setSelected((previous) =>
      previous.includes(id) ? previous.filter((value) => value !== id) : [...previous, id],
    )
  }

  function runBulk(operation: 'pause' | 'resume' | 'delete') {
    if (selected.length > 0) bulkMutation.mutate({ operation, target_ids: selected })
  }

  return (
    <AppLayout>
      <div className="flex flex-col gap-4">
        <div>
          <h1 className="text-section-title">Groups and sites</h1>
          <p className="text-label text-muted">
            Organize targets, apply bulk operations, and export the inventory.
          </p>
        </div>
        {error ? (
          <p role="status" className="text-body text-status-down">
            {error}
          </p>
        ) : null}

        <div className="grid gap-3 lg:grid-cols-2">
          <Card>
            <h2 className="mb-2 text-subsection-title">Device groups</h2>
            <form
              className="flex flex-wrap gap-2"
              onSubmit={(event) => {
                event.preventDefault()
                createGroupMutation.mutate({
                  name: groupName,
                  parent_group_id: groupParent ? Number(groupParent) : null,
                })
                setGroupName('')
              }}
            >
              <input
                className={`${INPUT} min-w-40 flex-1`}
                value={groupName}
                onChange={(event) => setGroupName(event.target.value)}
                placeholder="Group name"
                aria-label="Group name"
                required
              />
              <select
                className={INPUT}
                value={groupParent}
                onChange={(event) => setGroupParent(event.target.value)}
                aria-label="Parent group"
              >
                <option value="">Top-level group</option>
                {(groups.data ?? []).map((group) => (
                  <option key={group.id} value={group.id}>
                    {group.name}
                  </option>
                ))}
              </select>
              <Button type="submit" disabled={createGroupMutation.isPending}>
                Add group
              </Button>
            </form>
            <ul className="mt-3 divide-y divide-border">
              {(groups.data ?? []).map((group) => (
                <li
                  key={group.id}
                  className="flex items-center justify-between gap-2 py-2 text-body"
                >
                  <span>
                    {group.name}
                    {group.parent_group_id !== null ? (
                      <span className="ml-2 text-label text-muted">
                        under{' '}
                        {groups.data?.find((parent) => parent.id === group.parent_group_id)?.name}
                      </span>
                    ) : null}
                  </span>
                  <Button variant="secondary" onClick={() => deleteGroupMutation.mutate(group.id)}>
                    Delete
                  </Button>
                </li>
              ))}
            </ul>
          </Card>

          <Card>
            <h2 className="mb-2 text-subsection-title">Sites</h2>
            <form
              className="flex flex-wrap gap-2"
              onSubmit={(event) => {
                event.preventDefault()
                createSiteMutation.mutate({
                  name: siteName,
                  parent_site_id: siteParent ? Number(siteParent) : null,
                })
                setSiteName('')
              }}
            >
              <input
                className={`${INPUT} min-w-40 flex-1`}
                value={siteName}
                onChange={(event) => setSiteName(event.target.value)}
                placeholder="Site name"
                aria-label="Site name"
                required
              />
              <select
                className={INPUT}
                value={siteParent}
                onChange={(event) => setSiteParent(event.target.value)}
                aria-label="Parent site"
              >
                <option value="">Top-level site</option>
                {(sites.data ?? []).map((site) => (
                  <option key={site.id} value={site.id}>
                    {site.name}
                  </option>
                ))}
              </select>
              <Button type="submit" disabled={createSiteMutation.isPending}>
                Add site
              </Button>
            </form>
            <ul className="mt-3 divide-y divide-border">
              {(sites.data ?? []).map((site) => (
                <li
                  key={site.id}
                  className="flex items-center justify-between gap-2 py-2 text-body"
                >
                  <span>
                    {site.name}
                    {site.parent_site_id !== null ? (
                      <span className="ml-2 text-label text-muted">
                        under{' '}
                        {sites.data?.find((parent) => parent.id === site.parent_site_id)?.name}
                      </span>
                    ) : null}
                  </span>
                  <Button variant="secondary" onClick={() => deleteSiteMutation.mutate(site.id)}>
                    Delete
                  </Button>
                </li>
              ))}
            </ul>
          </Card>
        </div>

        <Card>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-subsection-title">Bulk target actions</h2>
            <div className="flex flex-wrap gap-2">
              <Button
                variant="secondary"
                disabled={!selected.length}
                onClick={() => runBulk('pause')}
              >
                Pause
              </Button>
              <Button
                variant="secondary"
                disabled={!selected.length}
                onClick={() => runBulk('resume')}
              >
                Resume
              </Button>
              <Button
                variant="secondary"
                disabled={!selected.length || !selectedGroup}
                onClick={() =>
                  bulkMutation.mutate({
                    operation: 'add_group',
                    target_ids: selected,
                    group_id: Number(selectedGroup),
                  })
                }
              >
                Add to group
              </Button>
              <select
                className={INPUT}
                value={selectedGroup}
                onChange={(event) => setSelectedGroup(event.target.value)}
                aria-label="Bulk group"
              >
                <option value="">Choose group</option>
                {(groups.data ?? []).map((group) => (
                  <option key={group.id} value={group.id}>
                    {group.name}
                  </option>
                ))}
              </select>
              <Button
                variant="secondary"
                disabled={!selected.length}
                onClick={() =>
                  bulkMutation.mutate({
                    operation: 'assign_site',
                    target_ids: selected,
                    site_id: selectedSite ? Number(selectedSite) : null,
                  })
                }
              >
                Assign site
              </Button>
              <select
                className={INPUT}
                value={selectedSite}
                onChange={(event) => setSelectedSite(event.target.value)}
                aria-label="Bulk site"
              >
                <option value="">No site</option>
                {(sites.data ?? []).map((site) => (
                  <option key={site.id} value={site.id}>
                    {site.name}
                  </option>
                ))}
              </select>
              <Button
                variant="secondary"
                onClick={() =>
                  void downloadTargetExport()
                    .then((blob) => saveDownload(blob, 'pingmonitor-targets.csv'))
                    .catch((cause: Error) => setError(cause.message))
                }
              >
                Export CSV
              </Button>
              <Button
                variant="secondary"
                disabled={!selected.length}
                onClick={() => {
                  if (window.confirm(`Delete ${selected.length} selected targets?`))
                    runBulk('delete')
                }}
              >
                Delete
              </Button>
            </div>
          </div>
          <label className="mt-4 block text-label font-medium" htmlFor="bulk-target-json">
            Bulk create targets (JSON array)
          </label>
          <div className="mt-1 flex flex-wrap gap-2">
            <textarea
              id="bulk-target-json"
              className="min-h-20 min-w-64 flex-1 rounded-control border border-control-border bg-surface p-2 font-mono text-label"
              value={bulkJson}
              onChange={(event) => setBulkJson(event.target.value)}
              placeholder={'[{"name":"Core router","host_or_ip":"192.0.2.1"}]'}
            />
            <Button
              variant="secondary"
              disabled={!bulkJson.trim() || createBulkMutation.isPending}
              onClick={() => {
                try {
                  const value: unknown = JSON.parse(bulkJson)
                  if (!isTargetInputArray(value)) {
                    throw new Error(
                      'Enter a JSON array with a name and host_or_ip for each target.',
                    )
                  }
                  createBulkMutation.mutate(value)
                } catch (cause) {
                  setError(cause instanceof Error ? cause.message : 'The JSON is invalid.')
                }
              }}
            >
              Create targets
            </Button>
          </div>
        </Card>

        <Card className="overflow-x-auto">
          <h2 className="mb-2 text-subsection-title">Targets ({targetRows.length})</h2>
          {targets.isError ? (
            <p className="text-body text-status-down">Could not load targets.</p>
          ) : null}
          <table className="w-full min-w-[600px] text-body">
            <thead>
              <tr className="border-b border-border text-left text-label text-muted">
                <th className="p-2">
                  <input
                    type="checkbox"
                    aria-label="Select all targets"
                    checked={targetRows.length > 0 && selected.length === targetRows.length}
                    onChange={(event) =>
                      setSelected(event.target.checked ? targetRows.map((row) => row.id) : [])
                    }
                  />
                </th>
                <th className="p-2">Target</th>
                <th className="p-2">Site</th>
                <th className="p-2">Groups</th>
                <th className="p-2">State</th>
              </tr>
            </thead>
            <tbody>
              {targetRows.map((target) => (
                <tr key={target.id} className="border-b border-border last:border-0">
                  <td className="p-2">
                    <input
                      type="checkbox"
                      aria-label={`Select ${target.name}`}
                      checked={selectedSet.has(target.id)}
                      onChange={() => toggleTarget(target.id)}
                    />
                  </td>
                  <td className="p-2">
                    {target.name}
                    <span className="ml-2 text-label text-muted">{target.host_or_ip}</span>
                  </td>
                  <td className="p-2">{target.site ?? '—'}</td>
                  <td className="p-2">{membershipsByTarget.get(target.id)?.join(', ') || '—'}</td>
                  <td className="p-2">
                    {target.enabled ? (target.state?.health_state ?? 'unknown') : 'paused'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </div>
    </AppLayout>
  )
}
