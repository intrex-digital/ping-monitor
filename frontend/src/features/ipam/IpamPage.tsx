import { useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, Network, RefreshCw, Search, Trash2 } from 'lucide-react'

import { AppLayout } from '@/app/AppLayout'
import {
  Badge,
  Button,
  Card,
  Input,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from '@/components'
import { useInventorySites } from '@/features/phase11/useInventorySites'
import { useTargets } from '@/features/targets/useTargets'
import {
  allocateIpamSubnet,
  createIpamPrefix,
  deleteIpamAddress,
  deleteIpamPrefix,
  exportIpamPrefixReservations,
  fetchIanaSpecialPrefixes,
  fetchIpamAddresses,
  fetchIpamPrefixes,
  saveIpamAddress,
  syncIanaSpecialPrefixes,
  updateIpamPrefix,
} from '@/services/ipam'
import type { IpamAddress, IpamAddressInput, IpamPrefix, IpamPrefixInput } from '@/services/ipam'

const INPUT = 'h-9 min-w-0 rounded-control border border-control-border bg-surface px-3 text-body'
const EMPTY_ADDRESS_FORM: IpamAddressInput = {
  name: '',
  kind: 'allocated',
  dns_name: '',
  usage: '',
  device_type: '',
  interface_name: '',
  mac: '',
  owner: '',
  department: '',
  location: '',
  vlan: '',
  ticket_reference: '',
  site_id: null,
  target_id: null,
  notes: '',
  custom_fields: {},
}

type Workspace = 'prefixes' | 'addresses' | 'iana'

function saveDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

function prefixInput(values: {
  cidr: string
  name: string
  source: IpamPrefixInput['source']
  status: IpamPrefixInput['status']
  sourceReference: string
  allocationDate: string
  expiryDate: string
  parentId: number | null
  siteId: number | null
  vrf: string
  vlan: string
  description: string
  tags: string
}): IpamPrefixInput {
  return {
    cidr: values.cidr.trim(),
    name: values.name.trim(),
    source: values.source,
    status: values.status,
    source_reference: values.sourceReference.trim() || null,
    allocation_date: values.allocationDate || null,
    expiry_date: values.expiryDate || null,
    parent_id: values.parentId,
    site_id: values.siteId,
    vrf: values.vrf.trim(),
    vlan: values.vlan.trim() || null,
    description: values.description.trim() || null,
    tags: values.tags
      .split(',')
      .map((tag) => tag.trim())
      .filter(Boolean),
  }
}

function emptyPrefixForm() {
  return {
    cidr: '',
    name: '',
    source: 'internal' as IpamPrefixInput['source'],
    status: 'active' as IpamPrefixInput['status'],
    sourceReference: '',
    allocationDate: '',
    expiryDate: '',
    parentId: null as number | null,
    siteId: null as number | null,
    vrf: 'default',
    vlan: '',
    description: '',
    tags: '',
  }
}

function parseCustomFields(text: string): Record<string, string> {
  const parsed: unknown = JSON.parse(text)
  if (parsed === null || typeof parsed !== 'object' || Array.isArray(parsed)) {
    throw new Error('Additional fields must be a JSON object of string values.')
  }
  const fields: Record<string, string> = {}
  for (const [key, value] of Object.entries(parsed)) {
    if (typeof value !== 'string') {
      throw new Error('Additional field values must all be strings.')
    }
    fields[key] = value
  }
  if (Object.keys(fields).length > 50) {
    throw new Error('You can add up to 50 additional fields.')
  }
  return fields
}

function suggestedSubnetLength(prefix: IpamPrefix): string {
  const maximum = prefix.family === 4 ? 32 : 128
  const minimum = Number(prefix.cidr.split('/')[1] ?? 0) + 1
  if (minimum > maximum) return ''
  return String(Math.min(maximum, Math.max(minimum, prefix.family === 4 ? 24 : 64)))
}

export function IpamPage() {
  const queryClient = useQueryClient()
  const [workspace, setWorkspace] = useState<Workspace>('prefixes')
  const [prefixSearch, setPrefixSearch] = useState('')
  const [ianaSearch, setIanaSearch] = useState('')
  const [selectedPrefixId, setSelectedPrefixId] = useState<number | null>(null)
  const [addressSearch, setAddressSearch] = useState('')
  const [submittedAddressSearch, setSubmittedAddressSearch] = useState('')
  const [addressCursor, setAddressCursor] = useState('0')
  const [cursorHistory, setCursorHistory] = useState<string[]>([])
  const [editingPrefixId, setEditingPrefixId] = useState<number | null>(null)
  const [prefixForm, setPrefixForm] = useState(emptyPrefixForm)
  const [subnetParent, setSubnetParent] = useState<IpamPrefix | null>(null)
  const [subnetLength, setSubnetLength] = useState('')
  const [subnetName, setSubnetName] = useState('')
  const [selectedAddress, setSelectedAddress] = useState<IpamAddress | null>(null)
  const [addressForm, setAddressForm] = useState<IpamAddressInput>(EMPTY_ADDRESS_FORM)
  const [customFieldsText, setCustomFieldsText] = useState('{}')
  const [error, setError] = useState<string | null>(null)

  const prefixesQuery = useQuery({
    queryKey: ['ipam-prefixes', prefixSearch],
    queryFn: () => fetchIpamPrefixes(prefixSearch),
  })
  const prefixes = useMemo(() => prefixesQuery.data ?? [], [prefixesQuery.data])
  const selectedPrefix = prefixes.find((prefix) => prefix.id === selectedPrefixId) ?? null
  const addressQuery = useQuery({
    queryKey: ['ipam-addresses', selectedPrefixId, addressCursor, submittedAddressSearch],
    queryFn: () =>
      fetchIpamAddresses(selectedPrefixId ?? 0, addressCursor, submittedAddressSearch || undefined),
    enabled: workspace === 'addresses' && selectedPrefixId !== null,
  })
  const ianaQuery = useQuery({
    queryKey: ['ipam-iana', ianaSearch],
    queryFn: () => fetchIanaSpecialPrefixes(ianaSearch),
    enabled: workspace === 'iana',
  })
  const sitesQuery = useInventorySites()
  const targetsQuery = useTargets()
  const sites = sitesQuery.data ?? []
  const targets = targetsQuery.data ?? []

  const invalidatePrefixes = () => {
    void queryClient.invalidateQueries({ queryKey: ['ipam-prefixes'] })
    void queryClient.invalidateQueries({ queryKey: ['ipam-addresses'] })
  }
  const prefixMutation = useMutation({
    mutationFn: (input: IpamPrefixInput) =>
      editingPrefixId === null ? createIpamPrefix(input) : updateIpamPrefix(editingPrefixId, input),
    onSuccess: (prefix) => {
      setError(null)
      setEditingPrefixId(null)
      setPrefixForm(emptyPrefixForm())
      setSelectedPrefixId(prefix.id)
      invalidatePrefixes()
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const deletePrefixMutation = useMutation({
    mutationFn: deleteIpamPrefix,
    onSuccess: () => {
      setError(null)
      setSelectedPrefixId(null)
      invalidatePrefixes()
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const subnetMutation = useMutation({
    mutationFn: () => {
      if (!subnetParent) throw new Error('Choose a parent prefix.')
      return allocateIpamSubnet(subnetParent.id, {
        new_prefix: Number(subnetLength),
        name: subnetName,
        source: 'internal',
      })
    },
    onSuccess: (prefix) => {
      setError(`Allocated ${prefix.cidr} from ${subnetParent?.cidr ?? 'the parent prefix'}.`)
      setSubnetParent(null)
      setSubnetName('')
      setSubnetLength('')
      invalidatePrefixes()
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const saveAddressMutation = useMutation({
    mutationFn: (form: IpamAddressInput) => {
      if (!selectedPrefix || !selectedAddress) throw new Error('Choose a prefix and address.')
      return saveIpamAddress(
        selectedPrefix.id,
        selectedAddress.address,
        {
          ...form,
          name: form.name.trim(),
          custom_fields: form.custom_fields ?? {},
        },
        selectedAddress.reservation_id,
      )
    },
    onSuccess: () => {
      setError(null)
      setSelectedAddress(null)
      void queryClient.invalidateQueries({ queryKey: ['ipam-addresses'] })
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const removeAddressMutation = useMutation({
    mutationFn: () => {
      if (!selectedPrefix || !selectedAddress) throw new Error('Choose an address record.')
      return deleteIpamAddress(selectedPrefix.id, selectedAddress.address)
    },
    onSuccess: () => {
      setError(null)
      setSelectedAddress(null)
      void queryClient.invalidateQueries({ queryKey: ['ipam-addresses'] })
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const syncIanaMutation = useMutation({
    mutationFn: syncIanaSpecialPrefixes,
    onSuccess: (result) => {
      setError(
        `Updated IANA reference: ${result.ipv4_records} IPv4 and ${result.ipv6_records} IPv6 entries.`,
      )
      void queryClient.invalidateQueries({ queryKey: ['ipam-iana'] })
    },
    onError: (cause: Error) => setError(cause.message),
  })

  const availablePrefixCount = useMemo(
    () => prefixes.filter((prefix) => prefix.status === 'active').length,
    [prefixes],
  )

  function editPrefix(prefix: IpamPrefix) {
    setEditingPrefixId(prefix.id)
    setPrefixForm({
      cidr: prefix.cidr,
      name: prefix.name,
      source: prefix.source,
      status: prefix.status,
      sourceReference: prefix.source_reference ?? '',
      allocationDate: prefix.allocation_date ?? '',
      expiryDate: prefix.expiry_date ?? '',
      parentId: prefix.parent_id,
      siteId: prefix.site_id,
      vrf: prefix.vrf,
      vlan: prefix.vlan ?? '',
      description: prefix.description ?? '',
      tags: prefix.tags.join(', '),
    })
  }

  function openAddresses(prefix: IpamPrefix) {
    setSelectedPrefixId(prefix.id)
    setAddressCursor('0')
    setCursorHistory([])
    setAddressSearch('')
    setSubmittedAddressSearch('')
    setSelectedAddress(null)
    setWorkspace('addresses')
  }

  function openAddressRecord(address: IpamAddress) {
    setSelectedAddress(address)
    setAddressForm({
      name: address.name ?? '',
      kind: address.state === 'reserved' || address.state === 'dhcp' ? address.state : 'allocated',
      dns_name: address.dns_name ?? '',
      usage: address.usage ?? '',
      device_type: address.device_type ?? '',
      interface_name: address.interface_name ?? '',
      mac: address.mac ?? '',
      owner: address.owner ?? '',
      department: address.department ?? '',
      location: address.location ?? '',
      vlan: address.vlan ?? '',
      ticket_reference: address.ticket_reference ?? '',
      site_id: address.site_id,
      target_id: address.target_id,
      notes: address.notes ?? '',
      custom_fields: address.custom_fields ?? {},
    })
    setCustomFieldsText(JSON.stringify(address.custom_fields ?? {}, null, 2))
  }

  function submitPrefix(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    prefixMutation.mutate(prefixInput(prefixForm))
  }

  const tabs: readonly { id: Workspace; label: string }[] = [
    { id: 'prefixes', label: 'Managed prefixes' },
    { id: 'addresses', label: 'Address table' },
    { id: 'iana', label: 'IANA reference' },
  ]

  return (
    <AppLayout>
      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="text-section-title">IP Address Management</h1>
            <p className="text-label text-muted">
              Track delegated space, subnet it safely, and manage each address with its operational
              record.
            </p>
          </div>
          <Badge tone="up">
            <Network aria-hidden="true" className="mr-1 inline size-3.5" />
            IPv4 + IPv6
          </Badge>
        </div>

        {error ? (
          <div
            role="status"
            className="flex flex-wrap items-center justify-between gap-2 rounded-card border border-border bg-surface p-3 text-body"
          >
            <span>{error}</span>
            <Button variant="ghost" onClick={() => setError(null)}>
              Dismiss
            </Button>
          </div>
        ) : null}

        <div className="grid gap-3 sm:grid-cols-3">
          <Card>
            <p className="text-label text-muted">Managed prefixes</p>
            <p className="mt-1 text-subsection-title">{prefixes.length}</p>
          </Card>
          <Card>
            <p className="text-label text-muted">Active in current result</p>
            <p className="mt-1 text-subsection-title">{availablePrefixCount}</p>
          </Card>
          <Card>
            <p className="text-label text-muted">IANA registry</p>
            <p className="mt-1 text-subsection-title">
              {ianaQuery.data?.length ?? '—'}{' '}
              <span className="text-label font-normal">loaded matches</span>
            </p>
          </Card>
        </div>

        <div className="flex flex-wrap gap-2" role="tablist" aria-label="IPAM workspace">
          {tabs.map((tab) => (
            <Button
              key={tab.id}
              role="tab"
              aria-selected={workspace === tab.id}
              variant={workspace === tab.id ? 'primary' : 'secondary'}
              onClick={() => setWorkspace(tab.id)}
            >
              {tab.label}
            </Button>
          ))}
        </div>

        {workspace === 'prefixes' ? (
          <>
            <Card>
              <h2 className="mb-1 text-subsection-title">
                {editingPrefixId === null ? 'Register a prefix' : 'Edit prefix'}
              </h2>
              <p className="mb-3 text-label text-muted">
                Record address space your organization manages. Prefixes in the same VRF cannot
                overlap unless one is a child of the other.
              </p>
              <form className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4" onSubmit={submitPrefix}>
                <Input
                  label="CIDR prefix"
                  placeholder="10.20.0.0/16 or 2001:db8:20::/48"
                  value={prefixForm.cidr}
                  onChange={(event) =>
                    setPrefixForm((current) => ({ ...current, cidr: event.target.value }))
                  }
                  required
                />
                <Input
                  label="Prefix name"
                  placeholder="Head office"
                  value={prefixForm.name}
                  onChange={(event) =>
                    setPrefixForm((current) => ({ ...current, name: event.target.value }))
                  }
                  required
                />
                <label className="flex flex-col gap-1 text-label">
                  Allocation source
                  <select
                    className={INPUT}
                    value={prefixForm.source}
                    onChange={(event) =>
                      setPrefixForm((current) => ({
                        ...current,
                        source: event.target.value as IpamPrefixInput['source'],
                      }))
                    }
                  >
                    <option value="internal">Internal</option>
                    <option value="rir">RIR delegated</option>
                    <option value="isp">ISP</option>
                    <option value="iana">IANA</option>
                    <option value="other">Other</option>
                  </select>
                </label>
                <label className="flex flex-col gap-1 text-label">
                  Lifecycle status
                  <select
                    className={INPUT}
                    value={prefixForm.status}
                    onChange={(event) =>
                      setPrefixForm((current) => ({
                        ...current,
                        status: event.target.value as IpamPrefixInput['status'],
                      }))
                    }
                  >
                    <option value="active">Active</option>
                    <option value="reserved">Reserved for future use</option>
                    <option value="quarantine">Quarantine</option>
                  </select>
                </label>
                <Input
                  label="VRF"
                  value={prefixForm.vrf}
                  onChange={(event) =>
                    setPrefixForm((current) => ({ ...current, vrf: event.target.value }))
                  }
                  required
                />
                <label className="flex flex-col gap-1 text-label">
                  Parent prefix
                  <select
                    className={INPUT}
                    value={prefixForm.parentId ?? ''}
                    onChange={(event) =>
                      setPrefixForm((current) => ({
                        ...current,
                        parentId: event.target.value ? Number(event.target.value) : null,
                      }))
                    }
                  >
                    <option value="">Root prefix</option>
                    {prefixes
                      .filter(
                        (prefix) => prefix.id !== editingPrefixId && prefix.vrf === prefixForm.vrf,
                      )
                      .map((prefix) => (
                        <option key={prefix.id} value={prefix.id}>
                          {prefix.cidr} · {prefix.name}
                        </option>
                      ))}
                  </select>
                </label>
                <label className="flex flex-col gap-1 text-label">
                  Site
                  <select
                    className={INPUT}
                    value={prefixForm.siteId ?? ''}
                    onChange={(event) =>
                      setPrefixForm((current) => ({
                        ...current,
                        siteId: event.target.value ? Number(event.target.value) : null,
                      }))
                    }
                  >
                    <option value="">No site</option>
                    {sites.map((site) => (
                      <option key={site.id} value={site.id}>
                        {site.name}
                      </option>
                    ))}
                  </select>
                </label>
                <Input
                  label="Source / allocation reference"
                  placeholder="RIR record, ISP order or ticket"
                  value={prefixForm.sourceReference}
                  onChange={(event) =>
                    setPrefixForm((current) => ({
                      ...current,
                      sourceReference: event.target.value,
                    }))
                  }
                />
                <Input
                  label="Allocation date"
                  type="date"
                  value={prefixForm.allocationDate}
                  onChange={(event) =>
                    setPrefixForm((current) => ({
                      ...current,
                      allocationDate: event.target.value,
                    }))
                  }
                />
                <Input
                  label="Expiry date"
                  type="date"
                  value={prefixForm.expiryDate}
                  onChange={(event) =>
                    setPrefixForm((current) => ({ ...current, expiryDate: event.target.value }))
                  }
                />
                <Input
                  label="VLAN"
                  value={prefixForm.vlan}
                  onChange={(event) =>
                    setPrefixForm((current) => ({ ...current, vlan: event.target.value }))
                  }
                />
                <Input
                  label="Tags (comma separated)"
                  value={prefixForm.tags}
                  onChange={(event) =>
                    setPrefixForm((current) => ({ ...current, tags: event.target.value }))
                  }
                />
                <label className="flex flex-col gap-1 text-label sm:col-span-2 xl:col-span-4">
                  Description
                  <textarea
                    className="min-h-16 rounded-control border border-control-border bg-surface p-2 text-body"
                    value={prefixForm.description}
                    onChange={(event) =>
                      setPrefixForm((current) => ({
                        ...current,
                        description: event.target.value,
                      }))
                    }
                  />
                </label>
                <div className="flex flex-wrap gap-2 sm:col-span-2 xl:col-span-4">
                  <Button type="submit" isLoading={prefixMutation.isPending}>
                    {editingPrefixId === null ? 'Add prefix' : 'Save prefix'}
                  </Button>
                  {editingPrefixId !== null ? (
                    <Button
                      variant="secondary"
                      onClick={() => {
                        setEditingPrefixId(null)
                        setPrefixForm(emptyPrefixForm())
                      }}
                    >
                      Cancel edit
                    </Button>
                  ) : null}
                </div>
              </form>
            </Card>

            {subnetParent ? (
              <Card>
                <h2 className="mb-2 text-subsection-title">
                  Allocate subnet from {subnetParent.cidr}
                </h2>
                <div className="grid gap-2 sm:grid-cols-[1fr_180px_auto]">
                  <Input
                    label="Subnet name"
                    value={subnetName}
                    onChange={(event) => setSubnetName(event.target.value)}
                    required
                  />
                  <Input
                    label="New prefix length"
                    type="number"
                    min={Number(subnetParent.cidr.split('/')[1] ?? 0) + 1}
                    max={subnetParent.family === 4 ? 32 : 128}
                    value={subnetLength}
                    onChange={(event) => setSubnetLength(event.target.value)}
                    placeholder={subnetParent.family === 4 ? '24' : '64'}
                    required
                  />
                  <div className="flex items-end gap-2">
                    <Button
                      onClick={() => subnetMutation.mutate()}
                      disabled={
                        !subnetName.trim() ||
                        !subnetLength ||
                        Number(subnetLength) <= Number(subnetParent.cidr.split('/')[1] ?? 0) ||
                        Number(subnetLength) > (subnetParent.family === 4 ? 32 : 128)
                      }
                      isLoading={subnetMutation.isPending}
                    >
                      Allocate first free subnet
                    </Button>
                    <Button variant="secondary" onClick={() => setSubnetParent(null)}>
                      Cancel
                    </Button>
                  </div>
                </div>
              </Card>
            ) : null}

            <Card>
              <div className="mb-3 flex flex-wrap items-end justify-between gap-2">
                <div>
                  <h2 className="text-subsection-title">Managed prefixes</h2>
                  <p className="text-label text-muted">
                    {prefixes.length} result(s), shown as a parent/child hierarchy.
                  </p>
                </div>
                <div className="flex gap-2">
                  <Input
                    label="Filter prefixes"
                    value={prefixSearch}
                    onChange={(event) => setPrefixSearch(event.target.value)}
                    placeholder="CIDR, name, or VRF"
                  />
                  <Button
                    variant="secondary"
                    aria-label="Refresh prefixes"
                    onClick={() => void prefixesQuery.refetch()}
                  >
                    <RefreshCw aria-hidden="true" className="size-4" />
                    Refresh
                  </Button>
                </div>
              </div>
              <Table>
                <TableHead>
                  <TableRow>
                    <TableHeaderCell>Prefix / name</TableHeaderCell>
                    <TableHeaderCell>Family / size</TableHeaderCell>
                    <TableHeaderCell>VRF</TableHeaderCell>
                    <TableHeaderCell>Status</TableHeaderCell>
                    <TableHeaderCell>Source</TableHeaderCell>
                    <TableHeaderCell>Site / VLAN</TableHeaderCell>
                    <TableHeaderCell>Actions</TableHeaderCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {prefixes.map((prefix) => (
                    <TableRow key={prefix.id}>
                      <TableCell>
                        <div className="font-mono">{prefix.cidr}</div>
                        <div className="text-label text-muted">
                          {prefix.parent_id ? '↳ ' : ''}
                          {prefix.name}
                        </div>
                      </TableCell>
                      <TableCell>
                        IPv{prefix.family} · {BigInt(prefix.address_count).toLocaleString()} IPs
                      </TableCell>
                      <TableCell>{prefix.vrf}</TableCell>
                      <TableCell>
                        <Badge tone={prefix.status === 'active' ? 'up' : 'warning'}>
                          {prefix.status}
                        </Badge>
                      </TableCell>
                      <TableCell>{prefix.source.toUpperCase()}</TableCell>
                      <TableCell>
                        {sites.find((site) => site.id === prefix.site_id)?.name ?? '—'} ·{' '}
                        {prefix.vlan ?? 'no VLAN'}
                      </TableCell>
                      <TableCell>
                        <div className="flex flex-wrap gap-1">
                          <Button variant="secondary" onClick={() => openAddresses(prefix)}>
                            Addresses
                          </Button>
                          <Button
                            variant="secondary"
                            onClick={() => {
                              setSubnetParent(prefix)
                              setSubnetLength(suggestedSubnetLength(prefix))
                              setSubnetName('')
                            }}
                          >
                            Subnet
                          </Button>
                          <Button variant="secondary" onClick={() => editPrefix(prefix)}>
                            Edit
                          </Button>
                          <Button
                            variant="destructive"
                            aria-label={`Delete ${prefix.cidr}`}
                            onClick={() => {
                              if (window.confirm(`Delete ${prefix.cidr}?`)) {
                                deletePrefixMutation.mutate(prefix.id)
                              }
                            }}
                          >
                            <Trash2 aria-hidden="true" className="size-4" />
                          </Button>
                        </div>
                      </TableCell>
                    </TableRow>
                  ))}
                  {prefixes.length === 0 ? (
                    <TableRow>
                      <TableCell colSpan={7}>
                        {prefixesQuery.isLoading
                          ? 'Loading prefixes…'
                          : 'No managed prefixes yet. Register your first allocation above.'}
                      </TableCell>
                    </TableRow>
                  ) : null}
                </TableBody>
              </Table>
            </Card>
          </>
        ) : null}

        {workspace === 'addresses' ? (
          <Card>
            <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
              <div>
                <h2 className="text-subsection-title">Address table</h2>
                <p className="text-label text-muted">
                  Each row is generated on demand; huge IPv6 prefixes remain browsable without
                  storing every address.
                </p>
              </div>
              <div className="flex flex-wrap items-end gap-2">
                <label className="flex flex-col gap-1 text-label">
                  Prefix
                  <select
                    className={INPUT}
                    value={selectedPrefixId ?? ''}
                    onChange={(event) => {
                      setSelectedPrefixId(event.target.value ? Number(event.target.value) : null)
                      setAddressCursor('0')
                      setCursorHistory([])
                      setSelectedAddress(null)
                    }}
                  >
                    <option value="">Select a managed prefix</option>
                    {prefixes.map((prefix) => (
                      <option key={prefix.id} value={prefix.id}>
                        {prefix.cidr} · {prefix.name}
                      </option>
                    ))}
                  </select>
                </label>
                <div className="flex flex-col gap-1 text-label">
                  <div className="flex items-end gap-1">
                    <Input
                      label="Find exact IP"
                      value={addressSearch}
                      onChange={(event) => setAddressSearch(event.target.value)}
                      placeholder="Address"
                    />
                    <Button
                      variant="secondary"
                      aria-label="Search IP address"
                      disabled={!selectedPrefixId || !addressSearch.trim()}
                      onClick={() => {
                        setSubmittedAddressSearch(addressSearch.trim())
                        setAddressCursor('0')
                        setCursorHistory([])
                      }}
                    >
                      <Search aria-hidden="true" className="size-4" />
                      Search
                    </Button>
                    {submittedAddressSearch ? (
                      <Button
                        variant="secondary"
                        onClick={() => {
                          setAddressSearch('')
                          setSubmittedAddressSearch('')
                          setAddressCursor('0')
                          setCursorHistory([])
                        }}
                      >
                        Clear
                      </Button>
                    ) : null}
                  </div>
                </div>
                {selectedPrefix ? (
                  <Button
                    variant="secondary"
                    onClick={() =>
                      void exportIpamPrefixReservations(selectedPrefix.id)
                        .then((blob) =>
                          saveDownload(
                            blob,
                            `pulsemonitor-prefix-${selectedPrefix.id}-records.csv`,
                          ),
                        )
                        .catch((cause: Error) => setError(cause.message))
                    }
                  >
                    <Download aria-hidden="true" className="size-4" />
                    Export records
                  </Button>
                ) : null}
              </div>
            </div>
            {!selectedPrefix ? (
              <p className="rounded-control bg-background p-4 text-body text-muted">
                Select a managed prefix to browse its address space.
              </p>
            ) : (
              <>
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-label text-muted">
                  <span>
                    {selectedPrefix.cidr} ·{' '}
                    {addressQuery.data?.total_count ?? selectedPrefix.address_count} total addresses
                    · showing {addressQuery.data?.results.length ?? 0}
                  </span>
                  <span>Cursor offset: {addressQuery.data?.cursor ?? addressCursor}</span>
                </div>
                <Table>
                  <TableHead>
                    <TableRow>
                      <TableHeaderCell>IP address</TableHeaderCell>
                      <TableHeaderCell>State</TableHeaderCell>
                      <TableHeaderCell>DNS / record</TableHeaderCell>
                      <TableHeaderCell>Usage / device</TableHeaderCell>
                      <TableHeaderCell>Owner / location</TableHeaderCell>
                      <TableHeaderCell>MAC / VLAN</TableHeaderCell>
                      <TableHeaderCell>Target / site</TableHeaderCell>
                      <TableHeaderCell>Action</TableHeaderCell>
                    </TableRow>
                  </TableHead>
                  <TableBody>
                    {(addressQuery.data?.results ?? []).map((address) => (
                      <TableRow key={address.address}>
                        <TableCell className="font-mono">{address.address}</TableCell>
                        <TableCell>
                          <Badge
                            tone={
                              address.state === 'free'
                                ? 'up'
                                : address.state === 'network' || address.state === 'broadcast'
                                  ? 'neutral'
                                  : 'warning'
                            }
                          >
                            {address.state}
                          </Badge>
                        </TableCell>
                        <TableCell>{address.dns_name ?? address.name ?? address.address}</TableCell>
                        <TableCell>
                          {address.usage ?? '—'} · {address.device_type ?? '—'}
                        </TableCell>
                        <TableCell>
                          {address.owner ?? '—'} · {address.location ?? '—'}
                        </TableCell>
                        <TableCell>
                          {address.mac ?? '—'} · {address.vlan ?? '—'}
                        </TableCell>
                        <TableCell>
                          {address.target_name ??
                            targets.find((target) => target.id === address.target_id)?.name ??
                            (address.site_id
                              ? (sites.find((site) => site.id === address.site_id)?.name ?? 'site')
                              : '—')}
                        </TableCell>
                        <TableCell>
                          {address.state === 'network' || address.state === 'broadcast' ? (
                            'System'
                          ) : (
                            <Button variant="secondary" onClick={() => openAddressRecord(address)}>
                              {address.reservation_id ? 'Edit record' : 'Record IP'}
                            </Button>
                          )}
                        </TableCell>
                      </TableRow>
                    ))}
                    {addressQuery.data?.results.length === 0 ? (
                      <TableRow>
                        <TableCell colSpan={8}>No matching address in this prefix.</TableCell>
                      </TableRow>
                    ) : null}
                    {addressQuery.isLoading ? (
                      <TableRow>
                        <TableCell colSpan={8}>Loading address page…</TableCell>
                      </TableRow>
                    ) : null}
                  </TableBody>
                </Table>
                <div className="mt-3 flex justify-between gap-2">
                  <Button
                    variant="secondary"
                    disabled={cursorHistory.length === 0 || addressQuery.isFetching}
                    onClick={() => {
                      const previous = cursorHistory.at(-1)
                      if (previous !== undefined) {
                        setCursorHistory((history) => history.slice(0, -1))
                        setAddressCursor(previous)
                      }
                    }}
                  >
                    Previous page
                  </Button>
                  <Button
                    variant="secondary"
                    disabled={!addressQuery.data?.next_cursor || addressQuery.isFetching}
                    onClick={() => {
                      const next = addressQuery.data?.next_cursor
                      if (next) {
                        setCursorHistory((history) => [...history, addressCursor])
                        setAddressCursor(next)
                      }
                    }}
                  >
                    Next page
                  </Button>
                </div>
              </>
            )}
          </Card>
        ) : null}

        {selectedAddress && selectedPrefix && workspace === 'addresses' ? (
          <Card>
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-subsection-title">
                  Address record · <span className="font-mono">{selectedAddress.address}</span>
                </h2>
                <p className="text-label text-muted">
                  Save service, host, ownership, location, and ticket information for this IP.
                </p>
              </div>
              <Button variant="secondary" onClick={() => setSelectedAddress(null)}>
                Close
              </Button>
            </div>
            <form
              className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4"
              onSubmit={(event) => {
                event.preventDefault()
                try {
                  saveAddressMutation.mutate({
                    ...addressForm,
                    custom_fields: parseCustomFields(customFieldsText),
                  })
                } catch (cause) {
                  setError(cause instanceof Error ? cause.message : 'Invalid additional fields.')
                }
              }}
            >
              <Input
                label="Record name"
                required
                value={addressForm.name}
                onChange={(event) =>
                  setAddressForm((current) => ({ ...current, name: event.target.value }))
                }
              />
              <label className="flex flex-col gap-1 text-label">
                Address status
                <select
                  className={INPUT}
                  value={addressForm.kind}
                  onChange={(event) =>
                    setAddressForm((current) => ({
                      ...current,
                      kind: event.target.value as IpamAddressInput['kind'],
                    }))
                  }
                >
                  <option value="allocated">Allocated</option>
                  <option value="reserved">Reserved</option>
                  <option value="dhcp">DHCP</option>
                </select>
              </label>
              <Input
                label="DNS / hostname"
                value={addressForm.dns_name ?? ''}
                onChange={(event) =>
                  setAddressForm((current) => ({ ...current, dns_name: event.target.value }))
                }
              />
              <Input
                label="Usage / service"
                value={addressForm.usage ?? ''}
                onChange={(event) =>
                  setAddressForm((current) => ({ ...current, usage: event.target.value }))
                }
              />
              <Input
                label="Device type"
                value={addressForm.device_type ?? ''}
                onChange={(event) =>
                  setAddressForm((current) => ({ ...current, device_type: event.target.value }))
                }
              />
              <Input
                label="Interface"
                value={addressForm.interface_name ?? ''}
                onChange={(event) =>
                  setAddressForm((current) => ({
                    ...current,
                    interface_name: event.target.value,
                  }))
                }
              />
              <Input
                label="MAC address"
                value={addressForm.mac ?? ''}
                onChange={(event) =>
                  setAddressForm((current) => ({ ...current, mac: event.target.value }))
                }
              />
              <Input
                label="Owner"
                value={addressForm.owner ?? ''}
                onChange={(event) =>
                  setAddressForm((current) => ({ ...current, owner: event.target.value }))
                }
              />
              <Input
                label="Department"
                value={addressForm.department ?? ''}
                onChange={(event) =>
                  setAddressForm((current) => ({ ...current, department: event.target.value }))
                }
              />
              <Input
                label="Location"
                value={addressForm.location ?? ''}
                onChange={(event) =>
                  setAddressForm((current) => ({ ...current, location: event.target.value }))
                }
              />
              <Input
                label="VLAN"
                value={addressForm.vlan ?? ''}
                onChange={(event) =>
                  setAddressForm((current) => ({ ...current, vlan: event.target.value }))
                }
              />
              <Input
                label="Ticket / reference"
                value={addressForm.ticket_reference ?? ''}
                onChange={(event) =>
                  setAddressForm((current) => ({
                    ...current,
                    ticket_reference: event.target.value,
                  }))
                }
              />
              <label className="flex flex-col gap-1 text-label">
                Site
                <select
                  className={INPUT}
                  value={addressForm.site_id ?? ''}
                  onChange={(event) =>
                    setAddressForm((current) => ({
                      ...current,
                      site_id: event.target.value ? Number(event.target.value) : null,
                    }))
                  }
                >
                  <option value="">No site</option>
                  {sites.map((site) => (
                    <option key={site.id} value={site.id}>
                      {site.name}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex flex-col gap-1 text-label">
                Monitoring target
                <select
                  className={INPUT}
                  value={addressForm.target_id ?? ''}
                  onChange={(event) =>
                    setAddressForm((current) => ({
                      ...current,
                      target_id: event.target.value ? Number(event.target.value) : null,
                    }))
                  }
                >
                  <option value="">No linked target</option>
                  {targets.map((target) => (
                    <option key={target.id} value={target.id}>
                      {target.name} · {target.host_or_ip}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex flex-col gap-1 text-label sm:col-span-2 xl:col-span-4">
                Notes
                <textarea
                  className="min-h-16 rounded-control border border-control-border bg-surface p-2 text-body"
                  value={addressForm.notes ?? ''}
                  onChange={(event) =>
                    setAddressForm((current) => ({ ...current, notes: event.target.value }))
                  }
                />
              </label>
              <label className="flex flex-col gap-1 text-label sm:col-span-2 xl:col-span-4">
                Additional fields (JSON object with string values)
                <textarea
                  className="min-h-24 rounded-control border border-control-border bg-surface p-2 font-mono text-body"
                  value={customFieldsText}
                  onChange={(event) => setCustomFieldsText(event.target.value)}
                  spellCheck={false}
                />
              </label>
              <div className="flex flex-wrap gap-2 sm:col-span-2 xl:col-span-4">
                <Button type="submit" isLoading={saveAddressMutation.isPending}>
                  Save IP record
                </Button>
                {selectedAddress.reservation_id ? (
                  <Button
                    variant="destructive"
                    isLoading={removeAddressMutation.isPending}
                    onClick={(event) => {
                      event.preventDefault()
                      if (window.confirm(`Remove the record for ${selectedAddress.address}?`)) {
                        removeAddressMutation.mutate()
                      }
                    }}
                  >
                    Delete record
                  </Button>
                ) : null}
              </div>
            </form>
          </Card>
        ) : null}

        {workspace === 'iana' ? (
          <>
            <Card>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="text-subsection-title">IANA special-purpose address registries</h2>
                  <p className="max-w-3xl text-label text-muted">
                    Reference-only ranges and protocol properties from IANA. This is not a list of
                    public allocations made to your organization. Sync replaces the local snapshot
                    only after both IPv4 and IPv6 files download and validate.
                  </p>
                </div>
                <Button
                  onClick={() => syncIanaMutation.mutate()}
                  isLoading={syncIanaMutation.isPending}
                >
                  <RefreshCw aria-hidden="true" className="size-4" />
                  Sync from IANA
                </Button>
              </div>
              <div className="mt-3 grid gap-2 sm:grid-cols-2">
                <Input
                  label="Search registry"
                  placeholder="Prefix, name, RFC"
                  value={ianaSearch}
                  onChange={(event) => setIanaSearch(event.target.value)}
                />
                <div className="flex flex-col justify-end text-label text-muted">
                  Official sources:{' '}
                  <span>
                    <a
                      className="text-primary underline"
                      href="https://www.iana.org/assignments/iana-ipv4-special-registry/iana-ipv4-special-registry-1.csv"
                      target="_blank"
                      rel="noreferrer"
                    >
                      IPv4
                    </a>{' '}
                    ·{' '}
                    <a
                      className="text-primary underline"
                      href="https://www.iana.org/assignments/iana-ipv6-special-registry/iana-ipv6-special-registry-1.csv"
                      target="_blank"
                      rel="noreferrer"
                    >
                      IPv6
                    </a>
                  </span>
                </div>
              </div>
            </Card>
            <Card>
              <Table>
                <TableHead>
                  <TableRow>
                    <TableHeaderCell>Prefix</TableHeaderCell>
                    <TableHeaderCell>Registry name</TableHeaderCell>
                    <TableHeaderCell>RFC / allocated</TableHeaderCell>
                    <TableHeaderCell>Globally reachable</TableHeaderCell>
                    <TableHeaderCell>Forwardable</TableHeaderCell>
                    <TableHeaderCell>Reserved</TableHeaderCell>
                    <TableHeaderCell>Last synchronized</TableHeaderCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {(ianaQuery.data ?? []).map((entry) => (
                    <TableRow key={`${entry.family}-${entry.prefix}`}>
                      <TableCell className="font-mono">
                        IPv{entry.family} · {entry.prefix}
                      </TableCell>
                      <TableCell>{entry.name}</TableCell>
                      <TableCell>
                        {entry.rfc ?? '—'} · {entry.allocation_date ?? '—'}
                      </TableCell>
                      <TableCell>
                        {entry.globally_reachable === null
                          ? 'N/A'
                          : entry.globally_reachable
                            ? 'Yes'
                            : 'No'}
                      </TableCell>
                      <TableCell>
                        {entry.forwardable === null ? 'N/A' : entry.forwardable ? 'Yes' : 'No'}
                      </TableCell>
                      <TableCell>
                        {entry.reserved_by_protocol === null
                          ? 'N/A'
                          : entry.reserved_by_protocol
                            ? 'Yes'
                            : 'No'}
                      </TableCell>
                      <TableCell>{new Date(entry.synced_at).toLocaleString()}</TableCell>
                    </TableRow>
                  ))}
                  {ianaQuery.data?.length === 0 ? (
                    <TableRow>
                      <TableCell colSpan={7}>
                        {ianaQuery.isLoading
                          ? 'Loading registry…'
                          : 'No local IANA snapshot yet. Select “Sync from IANA” to load the authoritative CSV registries.'}
                      </TableCell>
                    </TableRow>
                  ) : null}
                </TableBody>
              </Table>
            </Card>
          </>
        ) : null}
      </div>
    </AppLayout>
  )
}
