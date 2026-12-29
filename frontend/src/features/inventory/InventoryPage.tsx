import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'

import { AppLayout } from '@/app/AppLayout'
import { Button, Card, QueryErrors } from '@/components'
import { useCreateTarget, useTargets } from '@/features/targets/useTargets'
import type { TargetInput } from '@/types/target'
import {
  calculateIpam,
  createReservation,
  deleteReservation,
  fetchAllocations,
  fetchReservations,
  importIpam,
  runDiscovery,
  wakeOnLan,
  exportIpam,
  checkMailHealth,
} from '@/services/phase6'
import type { IpamRange } from '@/services/phase6'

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
  const createTarget = useCreateTarget()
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
  const [ipamCidr, setIpamCidr] = useState('192.168.1.0/24')
  const [ipamRange, setIpamRange] = useState<IpamRange | null>(null)
  const [discoveryCidr, setDiscoveryCidr] = useState('192.168.1.0/24')
  const [discoveryMethod, setDiscoveryMethod] = useState<'icmp' | 'tcp'>('icmp')
  const [discoveryPort, setDiscoveryPort] = useState('443')
  const [reservationAddress, setReservationAddress] = useState('')
  const [reservationName, setReservationName] = useState('')
  const [wolMac, setWolMac] = useState('')
  const [wolSubnet, setWolSubnet] = useState('192.168.1.0/24')
  const [mailDomain, setMailDomain] = useState('')
  const [dkimSelector, setDkimSelector] = useState('')
  const [blocklistIp, setBlocklistIp] = useState('')

  const reservations = useQuery({
    queryKey: ['ip-reservations', ipamCidr],
    queryFn: () => fetchReservations(ipamCidr),
  })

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
  const ipamMutation = useMutation({
    mutationFn: calculateIpam,
    onSuccess: (range) => {
      setIpamRange(range)
      setError(null)
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const allocationMutation = useMutation({
    mutationFn: fetchAllocations,
    onError: (cause: Error) => setError(cause.message),
  })
  const reservationMutation = useMutation({
    mutationFn: createReservation,
    onSuccess: () => {
      setReservationAddress('')
      setReservationName('')
      setError(null)
      void reservations.refetch()
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const deleteReservationMutation = useMutation({
    mutationFn: deleteReservation,
    onSuccess: () => void reservations.refetch(),
    onError: (cause: Error) => setError(cause.message),
  })
  const discoveryMutation = useMutation({
    mutationFn: () =>
      runDiscovery(
        discoveryCidr,
        discoveryMethod,
        discoveryMethod === 'tcp' ? Number(discoveryPort) : undefined,
      ),
    onError: (cause: Error) => setError(cause.message),
  })
  const wolMutation = useMutation({
    mutationFn: () => wakeOnLan(wolMac, wolSubnet),
    onSuccess: (result) => setError(`Wake-on-LAN sent to ${result.mac} on ${result.broadcast}.`),
    onError: (cause: Error) => setError(cause.message),
  })
  const mailMutation = useMutation({
    mutationFn: () =>
      checkMailHealth({
        domain: mailDomain,
        dkim_selector: dkimSelector || undefined,
        blocklist_ip: blocklistIp || undefined,
        include_blocklists: true,
      }),
    onError: (cause: Error) => setError(cause.message),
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
        <QueryErrors
          items={[
            {
              resource: 'device groups',
              isError: groups.isError,
              error: groups.error,
              onRetry: () => void groups.refetch(),
            },
            {
              resource: 'sites',
              isError: sites.isError,
              error: sites.error,
              onRetry: () => void sites.refetch(),
            },
            {
              resource: 'group memberships',
              isError: memberships.isError,
              error: memberships.error,
              onRetry: () => void memberships.refetch(),
            },
            {
              resource: 'IP reservations',
              isError: reservations.isError,
              error: reservations.error,
              onRetry: () => void reservations.refetch(),
            },
          ]}
        />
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

        <div className="grid gap-3 lg:grid-cols-2">
          <Card>
            <h2 className="mb-2 text-subsection-title">IPAM</h2>
            <p className="mb-3 text-label text-muted">
              This panel provides quick subnet calculations and legacy reservations. Use{' '}
              <Link className="text-primary underline" to="/ipam">
                IP Address Management
              </Link>{' '}
              for managed prefixes, address records, assignments, and lease monitoring.
            </p>
            <div className="flex flex-wrap gap-2">
              <input
                className={`${INPUT} min-w-48`}
                value={ipamCidr}
                onChange={(event) => setIpamCidr(event.target.value)}
                aria-label="IPAM CIDR"
              />
              <Button
                variant="secondary"
                onClick={() => {
                  ipamMutation.mutate(ipamCidr)
                  allocationMutation.mutate(ipamCidr)
                }}
              >
                Calculate
              </Button>
              <Button
                variant="secondary"
                onClick={() =>
                  void exportIpam(ipamCidr)
                    .then((blob) => {
                      const url = URL.createObjectURL(blob)
                      const link = document.createElement('a')
                      link.href = url
                      link.download = 'pingmonitor-ipam.csv'
                      link.click()
                      URL.revokeObjectURL(url)
                    })
                    .catch((cause: Error) => setError(cause.message))
                }
              >
                Export CSV
              </Button>
              <label className="inline-flex h-9 cursor-pointer items-center rounded-control border border-control-border px-3 text-body">
                Import CSV
                <input
                  type="file"
                  accept=".csv,text/csv"
                  className="sr-only"
                  onChange={(event) => {
                    const file = event.target.files?.[0]
                    if (file) {
                      void importIpam(file)
                        .then((result) =>
                          setError(
                            `Imported ${result.imported} reservation(s); ${result.conflicts} conflict(s).`,
                          ),
                        )
                        .catch((cause: Error) => setError(cause.message))
                    }
                  }}
                />
              </label>
            </div>
            {ipamRange ? (
              <p className="mt-3 text-body text-muted">
                Network {ipamRange.network} · broadcast {ipamRange.broadcast} ·{' '}
                {ipamRange.usable_count} usable addresses
              </p>
            ) : null}
            {allocationMutation.data ? (
              <div className="mt-3 text-label text-muted">
                <p>
                  {allocationMutation.data.reserved_addresses.length} reservations ·{' '}
                  {allocationMutation.data.free_addresses.length} free ·{' '}
                  {allocationMutation.data.conflicts.length +
                    allocationMutation.data.reservation_conflicts.length}{' '}
                  conflicts
                </p>
              </div>
            ) : null}
            <div className="mt-3 flex flex-wrap gap-2">
              <input
                className={`${INPUT} min-w-36`}
                value={reservationAddress}
                onChange={(event) => setReservationAddress(event.target.value)}
                placeholder="Address"
                aria-label="Reservation address"
              />
              <input
                className={`${INPUT} min-w-36 flex-1`}
                value={reservationName}
                onChange={(event) => setReservationName(event.target.value)}
                placeholder="Reservation name"
                aria-label="Reservation name"
              />
              <Button
                variant="secondary"
                onClick={() =>
                  reservationMutation.mutate({
                    subnet: ipamCidr,
                    address: reservationAddress,
                    name: reservationName,
                    kind: 'reserved',
                  })
                }
                disabled={!reservationAddress || !reservationName}
              >
                Reserve
              </Button>
            </div>
            <ul className="mt-3 divide-y divide-border">
              {(reservations.data ?? []).map((reservation) => (
                <li
                  key={reservation.id}
                  className="flex items-center justify-between gap-2 py-2 text-body"
                >
                  <span>
                    {reservation.address} · {reservation.name}
                  </span>
                  <Button
                    variant="secondary"
                    onClick={() => deleteReservationMutation.mutate(reservation.id)}
                  >
                    Remove
                  </Button>
                </li>
              ))}
            </ul>
          </Card>

          <Card>
            <h2 className="mb-2 text-subsection-title">Subnet discovery</h2>
            <div className="flex flex-wrap gap-2">
              <input
                className={`${INPUT} min-w-48`}
                value={discoveryCidr}
                onChange={(event) => setDiscoveryCidr(event.target.value)}
                aria-label="Discovery CIDR"
              />
              <select
                className={INPUT}
                value={discoveryMethod}
                onChange={(event) => setDiscoveryMethod(event.target.value as 'icmp' | 'tcp')}
                aria-label="Discovery method"
              >
                <option value="icmp">ICMP</option>
                <option value="tcp">TCP</option>
              </select>
              {discoveryMethod === 'tcp' ? (
                <input
                  className={`${INPUT} w-24`}
                  type="number"
                  min="1"
                  max="65535"
                  value={discoveryPort}
                  onChange={(event) => setDiscoveryPort(event.target.value)}
                  aria-label="Discovery port"
                />
              ) : null}
              <Button
                onClick={() => discoveryMutation.mutate()}
                disabled={discoveryMutation.isPending}
              >
                Run bounded sweep
              </Button>
            </div>
            {discoveryMutation.data ? (
              <div className="mt-3">
                <p className="text-body">
                  {discoveryMutation.data.responsive_addresses} responsive of{' '}
                  {discoveryMutation.data.total_addresses}
                </p>
                <ul className="mt-2 max-h-56 overflow-y-auto text-label">
                  {discoveryMutation.data.results
                    .filter((row) => row.responsive)
                    .map((row) => (
                      <li key={row.address} className="border-b border-border py-1">
                        {row.address}
                        {row.hostname ? ` · ${row.hostname}` : ''}
                        {row.latency_ms !== null ? ` · ${row.latency_ms.toFixed(1)} ms` : ''}
                        {` · ${row.change_type}`}
                        <Button
                          variant="secondary"
                          className="ml-2 h-7"
                          onClick={() =>
                            createTarget.mutate({
                              name: row.hostname || row.address,
                              host_or_ip: row.address,
                              protocol: 'icmp',
                            })
                          }
                        >
                          Add target
                        </Button>
                      </li>
                    ))}
                </ul>
              </div>
            ) : null}
          </Card>
        </div>

        <Card>
          <h2 className="mb-2 text-subsection-title">Wake-on-LAN</h2>
          <div className="flex flex-wrap gap-2">
            <input
              className={`${INPUT} min-w-48`}
              value={wolMac}
              onChange={(event) => setWolMac(event.target.value)}
              placeholder="MAC address"
              aria-label="Wake-on-LAN MAC"
            />
            <input
              className={`${INPUT} min-w-48`}
              value={wolSubnet}
              onChange={(event) => setWolSubnet(event.target.value)}
              placeholder="Authorized subnet"
              aria-label="Wake-on-LAN subnet"
            />
            <Button
              variant="secondary"
              onClick={() => wolMutation.mutate()}
              disabled={wolMutation.isPending}
            >
              Send magic packet
            </Button>
          </div>
        </Card>

        <Card>
          <h2 className="mb-2 text-subsection-title">Mail health</h2>
          <div className="flex flex-wrap gap-2">
            <input
              className={`${INPUT} min-w-48`}
              value={mailDomain}
              onChange={(event) => setMailDomain(event.target.value)}
              placeholder="example.com"
              aria-label="Mail health domain"
            />
            <input
              className={`${INPUT} w-36`}
              value={dkimSelector}
              onChange={(event) => setDkimSelector(event.target.value)}
              placeholder="DKIM selector"
              aria-label="DKIM selector"
            />
            <input
              className={`${INPUT} w-40`}
              value={blocklistIp}
              onChange={(event) => setBlocklistIp(event.target.value)}
              placeholder="Source IP"
              aria-label="Mail blocklist source IP"
            />
            <Button
              variant="secondary"
              onClick={() => mailMutation.mutate()}
              disabled={mailMutation.isPending}
            >
              Check mail health
            </Button>
          </div>
          {mailMutation.data ? (
            <div className="mt-3 grid gap-2 text-label sm:grid-cols-2 lg:grid-cols-4">
              {(['spf', 'dmarc'] as const).map((kind) => (
                <p key={kind} className="rounded-control border border-border p-2">
                  {kind.toUpperCase()}: {String(mailMutation.data?.[kind].status ?? 'unknown')}
                  {mailMutation.data?.partial ? ' · partial results' : ''}
                </p>
              ))}
              {mailMutation.data.dkim ? (
                <p className="rounded-control border border-border p-2">
                  DKIM: {String(mailMutation.data.dkim.status)}
                </p>
              ) : null}
              <p className="rounded-control border border-border p-2">
                Blocklists: {mailMutation.data.blocklists.length}
                {' · '}Sources: {mailMutation.data.sources.join(', ')}
              </p>
            </div>
          ) : null}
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
