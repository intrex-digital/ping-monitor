import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'

import { AppLayout } from '@/app/AppLayout'
import { Button, Card, Dialog, QueryErrors } from '@/components'
import { useCreateTarget, useTargets } from '@/features/targets/useTargets'
import { SiteGroupDiagram } from '@/features/inventory/SiteGroupDiagram'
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
  createGroup,
  createSite,
  deleteGroup,
  deleteSite,
  fetchGroups,
  fetchMemberships,
  fetchSites,
  replaceGroupTargets,
  replaceSiteGroups,
  updateGroup,
  updateSite,
} from '@/services/inventory'
import type { InventoryGroup, InventorySite } from '@/services/inventory'

const INPUT = 'h-9 rounded-control border border-control-border bg-surface px-3 text-body'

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
  const [groupName, setGroupName] = useState('')
  const [groupParent, setGroupParent] = useState('')
  const [siteName, setSiteName] = useState('')
  const [siteParent, setSiteParent] = useState('')
  const [diagramSiteId, setDiagramSiteId] = useState('')
  const [editingGroup, setEditingGroup] = useState<InventoryGroup | null>(null)
  const [editingSite, setEditingSite] = useState<InventorySite | null>(null)
  const [managingGroup, setManagingGroup] = useState<InventoryGroup | null>(null)
  const [managingSite, setManagingSite] = useState<InventorySite | null>(null)
  const [groupEditName, setGroupEditName] = useState('')
  const [groupEditParent, setGroupEditParent] = useState('')
  const [groupEditDescription, setGroupEditDescription] = useState('')
  const [siteEditName, setSiteEditName] = useState('')
  const [siteEditParent, setSiteEditParent] = useState('')
  const [siteEditDescription, setSiteEditDescription] = useState('')
  const [managedTargetIds, setManagedTargetIds] = useState<number[]>([])
  const [managedGroupIds, setManagedGroupIds] = useState<number[]>([])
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
  const updateGroupMutation = useMutation({
    mutationFn: ({
      id,
      input,
    }: {
      id: number
      input: { name: string; parent_group_id: number | null; description: string | null }
    }) => updateGroup(id, input),
    ...mutationOptions,
    onSuccess: () => {
      mutationOptions.onSuccess()
      setEditingGroup(null)
    },
  })
  const updateSiteMutation = useMutation({
    mutationFn: ({
      id,
      input,
    }: {
      id: number
      input: { name: string; parent_site_id: number | null; description: string | null }
    }) => updateSite(id, input),
    ...mutationOptions,
    onSuccess: () => {
      mutationOptions.onSuccess()
      setEditingSite(null)
    },
  })
  const deleteGroupMutation = useMutation({ mutationFn: deleteGroup, ...mutationOptions })
  const deleteSiteMutation = useMutation({
    mutationFn: deleteSite,
    ...mutationOptions,
    onSuccess: (_result, siteId) => {
      mutationOptions.onSuccess()
      setDiagramSiteId((current) => (current === String(siteId) ? '' : current))
    },
  })
  const replaceGroupTargetsMutation = useMutation({
    mutationFn: ({ id, target_ids }: { id: number; target_ids: number[] }) =>
      replaceGroupTargets(id, target_ids),
    ...mutationOptions,
    onSuccess: () => {
      mutationOptions.onSuccess()
      setManagingGroup(null)
    },
  })
  const replaceSiteGroupsMutation = useMutation({
    mutationFn: ({ id, group_ids }: { id: number; group_ids: number[] }) =>
      replaceSiteGroups(id, group_ids),
    ...mutationOptions,
    onSuccess: () => {
      mutationOptions.onSuccess()
      setManagingSite(null)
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

  return (
    <AppLayout>
      <div className="flex flex-col gap-4">
        <div>
          <h1 className="text-section-title">Groups and sites</h1>
          <p className="text-label text-muted">
            Manage sites, groups and the monitored devices they contain.
          </p>
        </div>
        <QueryErrors
          items={[
            {
              resource: 'targets',
              isError: targets.isError,
              error: targets.error,
              onRetry: () => void targets.refetch(),
            },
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
                  className="flex flex-wrap items-center justify-between gap-2 py-2 text-body"
                >
                  <span>
                    {group.name}
                    {group.parent_group_id !== null ? (
                      <span className="ml-2 text-label text-muted">
                        under{' '}
                        {groups.data?.find((parent) => parent.id === group.parent_group_id)?.name}
                      </span>
                    ) : null}
                    {group.site_id !== null ? (
                      <span className="ml-2 text-label text-muted">
                        · {sites.data?.find((site) => site.id === group.site_id)?.name ?? 'Site'}
                      </span>
                    ) : null}
                  </span>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      variant="secondary"
                      onClick={() => {
                        setEditingGroup(group)
                        setGroupEditName(group.name)
                        setGroupEditParent(
                          group.parent_group_id === null ? '' : String(group.parent_group_id),
                        )
                        setGroupEditDescription(group.description ?? '')
                      }}
                    >
                      Edit
                    </Button>
                    <Button
                      variant="secondary"
                      disabled={
                        targets.isPending ||
                        targets.isError ||
                        memberships.isPending ||
                        memberships.isError
                      }
                      onClick={() => {
                        setManagingGroup(group)
                        setManagedTargetIds(
                          (memberships.data ?? [])
                            .filter((membership) => membership.group_id === group.id)
                            .map((membership) => membership.target_id),
                        )
                      }}
                    >
                      Manage
                    </Button>
                    <Button
                      variant="secondary"
                      onClick={() => deleteGroupMutation.mutate(group.id)}
                    >
                      Delete
                    </Button>
                  </div>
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
                  className="flex flex-wrap items-center justify-between gap-2 py-2 text-body"
                >
                  <span>
                    {site.name}
                    {site.parent_site_id !== null ? (
                      <span className="ml-2 text-label text-muted">
                        under{' '}
                        {sites.data?.find((parent) => parent.id === site.parent_site_id)?.name}
                      </span>
                    ) : null}
                    <span className="ml-2 text-label text-muted">
                      · {(groups.data ?? []).filter((group) => group.site_id === site.id).length}{' '}
                      groups
                    </span>
                  </span>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      variant="secondary"
                      onClick={() => {
                        setEditingSite(site)
                        setSiteEditName(site.name)
                        setSiteEditParent(
                          site.parent_site_id === null ? '' : String(site.parent_site_id),
                        )
                        setSiteEditDescription(site.description ?? '')
                      }}
                    >
                      Edit
                    </Button>
                    <Button
                      variant="secondary"
                      disabled={groups.isPending || groups.isError}
                      onClick={() => {
                        setManagingSite(site)
                        setManagedGroupIds(
                          (groups.data ?? [])
                            .filter((group) => group.site_id === site.id)
                            .map((group) => group.id),
                        )
                      }}
                    >
                      Manage
                    </Button>
                    <Button variant="secondary" onClick={() => deleteSiteMutation.mutate(site.id)}>
                      Delete
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          </Card>
        </div>

        <SiteGroupDiagram
          sites={sites.data ?? []}
          groups={groups.data ?? []}
          targets={targetRows}
          memberships={memberships.data ?? []}
          selectedSiteId={diagramSiteId}
          onSiteChange={setDiagramSiteId}
          targetsLoading={targets.isPending}
        />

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

        <Dialog
          open={editingGroup !== null}
          title={`Edit group${editingGroup ? `: ${editingGroup.name}` : ''}`}
          onClose={() => setEditingGroup(null)}
          footer={
            <>
              <Button variant="secondary" onClick={() => setEditingGroup(null)}>
                Cancel
              </Button>
              <Button
                type="submit"
                form="edit-group-form"
                isLoading={updateGroupMutation.isPending}
              >
                Save group
              </Button>
            </>
          }
        >
          <form
            id="edit-group-form"
            className="flex flex-col gap-3"
            onSubmit={(event) => {
              event.preventDefault()
              if (!editingGroup) return
              updateGroupMutation.mutate({
                id: editingGroup.id,
                input: {
                  name: groupEditName,
                  parent_group_id: groupEditParent ? Number(groupEditParent) : null,
                  description: groupEditDescription || null,
                },
              })
            }}
          >
            {updateGroupMutation.error ? (
              <p role="alert" className="text-label text-status-down">
                {updateGroupMutation.error.message}
              </p>
            ) : null}
            <label className="flex flex-col gap-1 text-label font-medium">
              Group name
              <input
                className={INPUT}
                value={groupEditName}
                onChange={(event) => setGroupEditName(event.target.value)}
                required
              />
            </label>
            <label className="flex flex-col gap-1 text-label font-medium">
              Parent group
              <select
                className={INPUT}
                value={groupEditParent}
                onChange={(event) => setGroupEditParent(event.target.value)}
              >
                <option value="">Top-level group</option>
                {(groups.data ?? [])
                  .filter((group) => group.id !== editingGroup?.id)
                  .map((group) => (
                    <option key={group.id} value={group.id}>
                      {group.name}
                    </option>
                  ))}
              </select>
            </label>
            <label className="flex flex-col gap-1 text-label font-medium">
              Description
              <textarea
                className="min-h-20 rounded-control border border-control-border bg-surface p-2 text-body"
                value={groupEditDescription}
                onChange={(event) => setGroupEditDescription(event.target.value)}
              />
            </label>
          </form>
        </Dialog>

        <Dialog
          open={editingSite !== null}
          title={`Edit site${editingSite ? `: ${editingSite.name}` : ''}`}
          onClose={() => setEditingSite(null)}
          footer={
            <>
              <Button variant="secondary" onClick={() => setEditingSite(null)}>
                Cancel
              </Button>
              <Button type="submit" form="edit-site-form" isLoading={updateSiteMutation.isPending}>
                Save site
              </Button>
            </>
          }
        >
          <form
            id="edit-site-form"
            className="flex flex-col gap-3"
            onSubmit={(event) => {
              event.preventDefault()
              if (!editingSite) return
              updateSiteMutation.mutate({
                id: editingSite.id,
                input: {
                  name: siteEditName,
                  parent_site_id: siteEditParent ? Number(siteEditParent) : null,
                  description: siteEditDescription || null,
                },
              })
            }}
          >
            {updateSiteMutation.error ? (
              <p role="alert" className="text-label text-status-down">
                {updateSiteMutation.error.message}
              </p>
            ) : null}
            <label className="flex flex-col gap-1 text-label font-medium">
              Site name
              <input
                className={INPUT}
                value={siteEditName}
                onChange={(event) => setSiteEditName(event.target.value)}
                required
              />
            </label>
            <label className="flex flex-col gap-1 text-label font-medium">
              Parent site
              <select
                className={INPUT}
                value={siteEditParent}
                onChange={(event) => setSiteEditParent(event.target.value)}
              >
                <option value="">Top-level site</option>
                {(sites.data ?? [])
                  .filter((site) => site.id !== editingSite?.id)
                  .map((site) => (
                    <option key={site.id} value={site.id}>
                      {site.name}
                    </option>
                  ))}
              </select>
            </label>
            <label className="flex flex-col gap-1 text-label font-medium">
              Description
              <textarea
                className="min-h-20 rounded-control border border-control-border bg-surface p-2 text-body"
                value={siteEditDescription}
                onChange={(event) => setSiteEditDescription(event.target.value)}
              />
            </label>
          </form>
        </Dialog>

        <Dialog
          open={managingGroup !== null}
          title={`Manage devices${managingGroup ? `: ${managingGroup.name}` : ''}`}
          onClose={() => setManagingGroup(null)}
          size="lg"
          footer={
            <>
              <Button variant="secondary" onClick={() => setManagingGroup(null)}>
                Cancel
              </Button>
              <Button
                type="submit"
                form="manage-group-form"
                isLoading={replaceGroupTargetsMutation.isPending}
                disabled={
                  managedTargetIds.length > 500 ||
                  targets.isPending ||
                  targets.isError ||
                  memberships.isPending ||
                  memberships.isError
                }
              >
                Save devices
              </Button>
            </>
          }
        >
          <form
            id="manage-group-form"
            onSubmit={(event) => {
              event.preventDefault()
              if (!managingGroup) return
              replaceGroupTargetsMutation.mutate({
                id: managingGroup.id,
                target_ids: managedTargetIds,
              })
            }}
          >
            <p className="mb-3 text-label text-muted">
              Select targets for this group. {managedTargetIds.length} selected (up to 500 per
              save).
            </p>
            {managedTargetIds.length > 500 ? (
              <p role="alert" className="mb-3 text-label text-status-down">
                Remove at least {managedTargetIds.length - 500} selection(s) to save.
              </p>
            ) : null}
            {replaceGroupTargetsMutation.error ? (
              <p role="alert" className="mb-3 text-label text-status-down">
                {replaceGroupTargetsMutation.error.message}
              </p>
            ) : null}
            {targets.isError || memberships.isError ? (
              <p role="alert" className="mb-3 text-label text-status-down">
                The device list or group assignments could not be loaded. Retry the failed query
                before saving.
              </p>
            ) : null}
            {targetRows.length ? (
              <ul className="max-h-[55vh] divide-y divide-border overflow-y-auto rounded-control border border-border">
                {targetRows.map((target) => (
                  <li key={target.id} className="px-3 py-2">
                    <label className="flex cursor-pointer items-center gap-3">
                      <input
                        type="checkbox"
                        checked={managedTargetIds.includes(target.id)}
                        onChange={() =>
                          setManagedTargetIds((current) =>
                            current.includes(target.id)
                              ? current.filter((id) => id !== target.id)
                              : [...current, target.id],
                          )
                        }
                      />
                      <span className="min-w-0">
                        <span className="block truncate text-body">{target.name}</span>
                        <span className="font-mono text-label text-muted">{target.host_or_ip}</span>
                      </span>
                    </label>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="rounded-control border border-border p-4 text-body text-muted">
                Add devices to Targets first, then manage this group.
              </p>
            )}
          </form>
        </Dialog>

        <Dialog
          open={managingSite !== null}
          title={`Manage groups${managingSite ? `: ${managingSite.name}` : ''}`}
          onClose={() => setManagingSite(null)}
          size="lg"
          footer={
            <>
              <Button variant="secondary" onClick={() => setManagingSite(null)}>
                Cancel
              </Button>
              <Button
                type="submit"
                form="manage-site-form"
                isLoading={replaceSiteGroupsMutation.isPending}
                disabled={managedGroupIds.length > 500 || groups.isPending || groups.isError}
              >
                Save groups
              </Button>
            </>
          }
        >
          <form
            id="manage-site-form"
            onSubmit={(event) => {
              event.preventDefault()
              if (!managingSite) return
              replaceSiteGroupsMutation.mutate({
                id: managingSite.id,
                group_ids: managedGroupIds,
              })
            }}
          >
            <p className="mb-3 text-label text-muted">
              A group belongs to one site. Selecting a group assigned elsewhere moves it here.
              Select up to 500 groups.
            </p>
            {managedGroupIds.length > 500 ? (
              <p role="alert" className="mb-3 text-label text-status-down">
                Remove at least {managedGroupIds.length - 500} selection(s) to save.
              </p>
            ) : null}
            {replaceSiteGroupsMutation.error ? (
              <p role="alert" className="mb-3 text-label text-status-down">
                {replaceSiteGroupsMutation.error.message}
              </p>
            ) : null}
            {groups.isError ? (
              <p role="alert" className="mb-3 text-label text-status-down">
                The group list could not be loaded. Retry the failed query before saving.
              </p>
            ) : null}
            {groups.data?.length ? (
              <ul className="max-h-[55vh] divide-y divide-border overflow-y-auto rounded-control border border-border">
                {groups.data.map((group) => {
                  const currentSite = sites.data?.find((site) => site.id === group.site_id)
                  return (
                    <li key={group.id} className="px-3 py-2">
                      <label className="flex cursor-pointer items-center justify-between gap-3">
                        <span className="flex min-w-0 items-center gap-3">
                          <input
                            type="checkbox"
                            checked={managedGroupIds.includes(group.id)}
                            onChange={() =>
                              setManagedGroupIds((current) =>
                                current.includes(group.id)
                                  ? current.filter((id) => id !== group.id)
                                  : [...current, group.id],
                              )
                            }
                          />
                          <span className="truncate text-body">{group.name}</span>
                        </span>
                        {currentSite && currentSite.id !== managingSite?.id ? (
                          <span className="shrink-0 text-label text-muted">
                            Currently in {currentSite.name}
                          </span>
                        ) : null}
                      </label>
                    </li>
                  )
                })}
              </ul>
            ) : (
              <p className="rounded-control border border-border p-4 text-body text-muted">
                Create a device group first, then manage its site.
              </p>
            )}
          </form>
        </Dialog>
      </div>
    </AppLayout>
  )
}
