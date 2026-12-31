import { useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Activity, Download, History, Network, RefreshCw, Search, Trash2 } from 'lucide-react'
import { Link } from 'react-router-dom'

import { AppLayout } from '@/app/AppLayout'
import {
  Badge,
  Button,
  Card,
  Dialog,
  Input,
  QueryErrors,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from '@/components'
import { useInventorySites } from '@/features/phase11/useInventorySites'
import { useTargets } from '@/features/targets/useTargets'
import { IpamManagerWorkspace } from '@/features/ipam/IpamManagerWorkspace'
import {
  allocateIpamSubnet,
  createIpamPrefix,
  deleteIpamAddress,
  deleteIpamPrefix,
  exportIpamPrefixReservations,
  fetchIanaSpecialPrefixes,
  fetchIpamAuditEvents,
  fetchIpamAddresses,
  fetchIpamMonitoring,
  fetchIpamPrefixes,
  fetchIpamRegistryBlocks,
  saveIpamAddress,
  saveIpamRegistryBlock,
  syncIanaSpecialPrefixes,
  updateIpamMonitoringSettings,
  updateIpamPrefix,
} from '@/services/ipam'
import type {
  IpamAddress,
  IpamAddressInput,
  IpamAuditEvent,
  IpamMonitoringSettings,
  IpamPrefix,
  IpamPrefixInput,
} from '@/services/ipam'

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
  customer_name: '',
  allocation_date: '',
  expiry_date: '',
  site_id: null,
  target_id: null,
  notes: '',
  custom_fields: {},
}

type Workspace = 'prefixes' | 'addresses' | 'manager' | 'iana' | 'monitoring' | 'activity'

const DEFAULT_MONITORING_SETTINGS: IpamMonitoringSettings = {
  expiry_warning_days: 30,
  expiry_critical_days: 7,
  subnet_utilization_warning_percent: 80,
  address_utilization_warning_percent: 80,
  quarantine_days: 90,
}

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
  quarantineUntil: string
  customerName: string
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
    quarantine_until: values.quarantineUntil || null,
    customer_name: values.customerName.trim() || null,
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
    quarantineUntil: '',
    customerName: '',
    parentId: null as number | null,
    siteId: null as number | null,
    vrf: 'default',
    vlan: '',
    description: '',
    tags: '',
    sourceType: 'apnic' as 'apnic' | 'upstream' | 'other',
    provider: '',
    contractReference: '',
    netname: '',
    dateReceived: '',
    returnDate: '',
    sourceNotes: '',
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

function descendantPrefixes(prefixes: IpamPrefix[], parentId: number): IpamPrefix[] {
  const result: IpamPrefix[] = []
  const queue = [parentId]
  while (queue.length > 0) {
    const id = queue.shift()
    if (id === undefined) break
    for (const prefix of prefixes) {
      if (prefix.parent_id === id) {
        result.push(prefix)
        queue.push(prefix.id)
      }
    }
  }
  return result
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
  const [subnetCustomer, setSubnetCustomer] = useState('')
  const [subnetAllocationDate, setSubnetAllocationDate] = useState('')
  const [subnetExpiryDate, setSubnetExpiryDate] = useState('')
  const [selectedAddress, setSelectedAddress] = useState<IpamAddress | null>(null)
  const [addressForm, setAddressForm] = useState<IpamAddressInput>(EMPTY_ADDRESS_FORM)
  const [customFieldsText, setCustomFieldsText] = useState('{}')
  const [monitoringSettingsDraft, setMonitoringSettingsDraft] =
    useState<IpamMonitoringSettings | null>(null)
  const [error, setError] = useState<string | null>(null)

  const prefixesQuery = useQuery({
    queryKey: ['ipam-prefixes', prefixSearch],
    queryFn: () => fetchIpamPrefixes(prefixSearch),
  })
  const prefixes = useMemo(() => prefixesQuery.data ?? [], [prefixesQuery.data])
  const rootPrefixes = useMemo(
    () => prefixes.filter((prefix) => prefix.parent_id === null),
    [prefixes],
  )
  const registryQuery = useQuery({
    queryKey: ['ipam-registry-blocks'],
    queryFn: fetchIpamRegistryBlocks,
  })
  const registryBlocks = registryQuery.data ?? []
  const selectedPrefix = prefixes.find((prefix) => prefix.id === selectedPrefixId) ?? null
  const selectedSubnets = selectedPrefix ? descendantPrefixes(prefixes, selectedPrefix.id) : []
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
  const monitoringQuery = useQuery({
    queryKey: ['ipam-monitoring'],
    queryFn: fetchIpamMonitoring,
    enabled: workspace === 'monitoring',
    refetchInterval: workspace === 'monitoring' ? 60_000 : false,
  })
  const auditQuery = useQuery({
    queryKey: ['ipam-audit-events', selectedPrefixId],
    queryFn: () => fetchIpamAuditEvents(selectedPrefixId ?? undefined),
    enabled: workspace === 'activity',
  })
  const activeMonitoringSettings =
    monitoringSettingsDraft ?? monitoringQuery.data?.settings ?? DEFAULT_MONITORING_SETTINGS
  const sitesQuery = useInventorySites()
  const targetsQuery = useTargets()
  const sites = sitesQuery.data ?? []
  const targets = targetsQuery.data ?? []

  const invalidatePrefixes = () => {
    void queryClient.invalidateQueries({ queryKey: ['ipam-prefixes'] })
    void queryClient.invalidateQueries({ queryKey: ['ipam-addresses'] })
    void queryClient.invalidateQueries({ queryKey: ['ipam-monitoring'] })
    void queryClient.invalidateQueries({ queryKey: ['ipam-audit-events'] })
  }
  const prefixMutation = useMutation({
    mutationFn: (input: IpamPrefixInput) =>
      editingPrefixId === null ? createIpamPrefix(input) : updateIpamPrefix(editingPrefixId, input),
    onSuccess: async (prefix) => {
      const hasSourceDetails =
        prefixForm.sourceType !== 'apnic' ||
        Boolean(
          prefixForm.provider ||
          prefixForm.contractReference ||
          prefixForm.netname ||
          prefixForm.dateReceived ||
          prefixForm.returnDate ||
          prefixForm.sourceNotes,
        )
      if (prefix.parent_id === null && hasSourceDetails) {
        await saveIpamRegistryBlock(prefix.id, {
          source_type: prefixForm.sourceType,
          provider: prefixForm.provider.trim() || null,
          contract_reference: prefixForm.contractReference.trim() || null,
          netname: prefixForm.netname.trim() || null,
          date_received: prefixForm.dateReceived || null,
          return_date: prefixForm.returnDate || null,
          notes: prefixForm.sourceNotes.trim() || null,
        })
      }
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
        customer_name: subnetCustomer.trim() || null,
        allocation_date: subnetAllocationDate || null,
        expiry_date: subnetExpiryDate || null,
      })
    },
    onSuccess: (prefix) => {
      setError(`Allocated ${prefix.cidr} from ${subnetParent?.cidr ?? 'the parent prefix'}.`)
      setSubnetParent(null)
      setSubnetName('')
      setSubnetLength('')
      setSubnetCustomer('')
      setSubnetAllocationDate('')
      setSubnetExpiryDate('')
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
      void queryClient.invalidateQueries({ queryKey: ['ipam-monitoring'] })
      void queryClient.invalidateQueries({ queryKey: ['ipam-audit-events'] })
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
      void queryClient.invalidateQueries({ queryKey: ['ipam-monitoring'] })
      void queryClient.invalidateQueries({ queryKey: ['ipam-audit-events'] })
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
  const monitoringSettingsMutation = useMutation({
    mutationFn: updateIpamMonitoringSettings,
    onSuccess: (settings) => {
      setMonitoringSettingsDraft(settings)
      setError('IPAM monitoring thresholds saved.')
      void queryClient.invalidateQueries({ queryKey: ['ipam-monitoring'] })
      void queryClient.invalidateQueries({ queryKey: ['ipam-audit-events'] })
    },
    onError: (cause: Error) => setError(cause.message),
  })

  const availablePrefixCount = useMemo(
    () => prefixes.filter((prefix) => prefix.status === 'active').length,
    [prefixes],
  )

  function editPrefix(prefix: IpamPrefix) {
    const block = registryBlocks.find((item) => item.prefix_id === prefix.id)
    setEditingPrefixId(prefix.id)
    setPrefixForm({
      cidr: prefix.cidr,
      name: prefix.name,
      source: prefix.source === 'iana' ? 'other' : prefix.source,
      status: prefix.status === 'released' ? 'active' : prefix.status,
      sourceReference: prefix.source_reference ?? '',
      allocationDate: prefix.allocation_date ?? '',
      expiryDate: prefix.expiry_date ?? '',
      quarantineUntil: prefix.quarantine_until ?? '',
      customerName: prefix.customer_name ?? '',
      parentId: prefix.parent_id,
      siteId: prefix.site_id,
      vrf: prefix.vrf,
      vlan: prefix.vlan ?? '',
      description: prefix.description ?? '',
      tags: prefix.tags.join(', '),
      sourceType: block?.source_type ?? 'apnic',
      provider: block?.provider ?? '',
      contractReference: block?.contract_reference ?? '',
      netname: block?.netname ?? '',
      dateReceived: block?.date_received ?? '',
      returnDate: block?.return_date ?? '',
      sourceNotes: block?.notes ?? '',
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
      customer_name: address.customer_name ?? '',
      allocation_date: address.allocation_date ?? '',
      expiry_date: address.expiry_date ?? '',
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
    { id: 'manager', label: 'ISP manager' },
    { id: 'iana', label: 'IANA reference' },
    { id: 'monitoring', label: 'Lease monitoring' },
    { id: 'activity', label: 'Change history' },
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
          <div className="flex flex-wrap items-center gap-2">
            <Link className="text-label text-primary underline" to="/inventory">
              Manage sites and groups
            </Link>
            <Badge tone="up">
              <Network aria-hidden="true" className="mr-1 inline size-3.5" />
              IPv4 + IPv6
            </Badge>
          </div>
        </div>

        <QueryErrors
          items={[
            {
              resource: 'managed prefixes',
              isError: prefixesQuery.isError,
              error: prefixesQuery.error,
              onRetry: () => void prefixesQuery.refetch(),
            },
            {
              resource: 'address records',
              isError: addressQuery.isError,
              error: addressQuery.error,
              onRetry: () => void addressQuery.refetch(),
            },
            {
              resource: 'IANA registry',
              isError: ianaQuery.isError,
              error: ianaQuery.error,
              onRetry: () => void ianaQuery.refetch(),
            },
            {
              resource: 'sites',
              isError: sitesQuery.isError,
              error: sitesQuery.error,
              onRetry: () => void sitesQuery.refetch(),
            },
            {
              resource: 'targets',
              isError: targetsQuery.isError,
              error: targetsQuery.error,
              onRetry: () => void targetsQuery.refetch(),
            },
          ]}
        />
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
            <p className="mt-1 text-subsection-title">{rootPrefixes.length}</p>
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
                {prefixForm.parentId === null ? (
                  <>
                    <label className="flex flex-col gap-1 text-label">
                      Source block type
                      <select
                        className={INPUT}
                        value={prefixForm.sourceType}
                        onChange={(event) =>
                          setPrefixForm((current) => ({
                            ...current,
                            sourceType: event.target.value as 'apnic' | 'upstream' | 'other',
                          }))
                        }
                      >
                        <option value="apnic">RIR / APNIC</option>
                        <option value="upstream">Upstream provider</option>
                        <option value="other">Other source</option>
                      </select>
                    </label>
                    <Input
                      label="Provider / RIR"
                      value={prefixForm.provider}
                      onChange={(event) =>
                        setPrefixForm((current) => ({
                          ...current,
                          provider: event.target.value,
                        }))
                      }
                    />
                    <Input
                      label="Contract reference"
                      value={prefixForm.contractReference}
                      onChange={(event) =>
                        setPrefixForm((current) => ({
                          ...current,
                          contractReference: event.target.value,
                        }))
                      }
                    />
                    <Input
                      label="Registry netname"
                      value={prefixForm.netname}
                      onChange={(event) =>
                        setPrefixForm((current) => ({
                          ...current,
                          netname: event.target.value,
                        }))
                      }
                    />
                    <Input
                      label="Date received"
                      type="date"
                      value={prefixForm.dateReceived}
                      onChange={(event) =>
                        setPrefixForm((current) => ({
                          ...current,
                          dateReceived: event.target.value,
                        }))
                      }
                    />
                    <Input
                      label="Mandatory return date"
                      type="date"
                      value={prefixForm.returnDate}
                      onChange={(event) =>
                        setPrefixForm((current) => ({
                          ...current,
                          returnDate: event.target.value,
                        }))
                      }
                    />
                    <Input
                      label="Source notes"
                      value={prefixForm.sourceNotes}
                      onChange={(event) =>
                        setPrefixForm((current) => ({
                          ...current,
                          sourceNotes: event.target.value,
                        }))
                      }
                    />
                  </>
                ) : null}
                <Input
                  label="Customer / downstream account"
                  value={prefixForm.customerName}
                  onChange={(event) =>
                    setPrefixForm((current) => ({
                      ...current,
                      customerName: event.target.value,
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
                {prefixForm.status === 'quarantine' ? (
                  <Input
                    label="Quarantine until"
                    type="date"
                    value={prefixForm.quarantineUntil}
                    onChange={(event) =>
                      setPrefixForm((current) => ({
                        ...current,
                        quarantineUntil: event.target.value,
                      }))
                    }
                    required
                  />
                ) : null}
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

            <Dialog
              open={subnetParent !== null}
              title={subnetParent ? `Subnets for ${subnetParent.cidr}` : 'Subnets'}
              onClose={() => setSubnetParent(null)}
              size="lg"
            >
              {subnetParent ? (
                <>
                  <h2 className="mb-2 text-subsection-title">
                    Allocate subnet from {subnetParent.cidr}
                  </h2>
                  <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-5">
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
                    <Input
                      label="Allocation date"
                      type="date"
                      value={subnetAllocationDate}
                      onChange={(event) => setSubnetAllocationDate(event.target.value)}
                    />
                    <Input
                      label="Expiry date"
                      type="date"
                      value={subnetExpiryDate}
                      onChange={(event) => setSubnetExpiryDate(event.target.value)}
                    />
                    <div className="flex items-end gap-2 xl:col-span-5">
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
                  <h2 className="mt-5 mb-2 text-subsection-title">Subnet list</h2>
                  {descendantPrefixes(prefixes, subnetParent.id).length ? (
                    <Table>
                      <TableHead>
                        <TableRow>
                          <TableHeaderCell>CIDR / name</TableHeaderCell>
                          <TableHeaderCell>Source</TableHeaderCell>
                          <TableHeaderCell>Actions</TableHeaderCell>
                        </TableRow>
                      </TableHead>
                      <TableBody>
                        {descendantPrefixes(prefixes, subnetParent.id).map((subnet) => (
                          <TableRow key={subnet.id}>
                            <TableCell>
                              <div className="font-mono">{subnet.cidr}</div>
                              <div className="text-label text-muted">{subnet.name}</div>
                            </TableCell>
                            <TableCell>{subnet.source.toUpperCase()}</TableCell>
                            <TableCell>
                              <div className="flex gap-2">
                                <Button
                                  variant="secondary"
                                  onClick={() => {
                                    editPrefix(subnet)
                                    setSubnetParent(null)
                                  }}
                                >
                                  Edit
                                </Button>
                                <Button
                                  variant="destructive"
                                  onClick={() => {
                                    if (window.confirm(`Remove ${subnet.cidr}?`)) {
                                      deletePrefixMutation.mutate(subnet.id)
                                    }
                                  }}
                                >
                                  Remove
                                </Button>
                              </div>
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  ) : (
                    <p className="text-label text-muted">No subnets allocated yet.</p>
                  )}
                </>
              ) : null}
            </Dialog>

            <Card>
              <div className="mb-3 flex flex-wrap items-end justify-between gap-2">
                <div>
                  <h2 className="text-subsection-title">Managed prefixes</h2>
                  <p className="text-label text-muted">
                    {rootPrefixes.length} root prefix(es); subnets are shown from the Subnet button.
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
                  {rootPrefixes.map((prefix) => (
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
                      <TableCell>
                        {prefix.source.toUpperCase()}
                        {prefix.customer_name ? (
                          <div className="text-label text-muted">{prefix.customer_name}</div>
                        ) : null}
                        {prefix.expiry_date ? (
                          <div className="text-label text-muted">Expires {prefix.expiry_date}</div>
                        ) : null}
                      </TableCell>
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
                              setSubnetCustomer('')
                              setSubnetAllocationDate('')
                              setSubnetExpiryDate('')
                            }}
                          >
                            Subnet
                          </Button>
                          <Button variant="secondary" onClick={() => editPrefix(prefix)}>
                            Edit
                          </Button>
                          <Button
                            variant="destructive"
                            aria-label={`Retire ${prefix.cidr}`}
                            onClick={() => {
                              if (
                                window.confirm(
                                  `Retire ${prefix.cidr}? Its record will be preserved and hidden from active inventory.`,
                                )
                              ) {
                                deletePrefixMutation.mutate(prefix.id)
                              }
                            }}
                          >
                            <Trash2 aria-hidden="true" className="size-4" />
                            Retire
                          </Button>
                        </div>
                      </TableCell>
                    </TableRow>
                  ))}
                  {rootPrefixes.length === 0 ? (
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
                    {rootPrefixes.map((prefix) => (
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
                {selectedSubnets.length ? (
                  <div className="mb-3 rounded-control border border-border bg-background p-3">
                    <h3 className="text-label font-medium">Subnets in this prefix</h3>
                    <div className="mt-2 flex flex-wrap gap-2">
                      {selectedSubnets.map((subnet) => (
                        <span
                          key={subnet.id}
                          className="rounded-control border border-border bg-surface px-2 py-1 font-mono text-label"
                        >
                          {subnet.cidr} · {subnet.name}
                        </span>
                      ))}
                    </div>
                  </div>
                ) : null}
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
                          {address.customer_name ?? address.owner ?? '—'} ·{' '}
                          {address.location ?? '—'}
                          {address.expiry_date ? (
                            <div className="text-label text-muted">
                              Expires {address.expiry_date}
                            </div>
                          ) : null}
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
                            <div className="flex flex-wrap gap-1">
                              <Button
                                variant="secondary"
                                onClick={() => openAddressRecord(address)}
                              >
                                {address.reservation_id ? 'Edit record' : 'Record IP'}
                              </Button>
                              {address.address ? (
                                <>
                                  <Link
                                    to={`/tools?tool=ip_lookup&target=${encodeURIComponent(address.address)}`}
                                    className="inline-flex h-9 items-center rounded-control border border-border px-2.5 text-label font-medium text-primary hover:bg-background"
                                  >
                                    IP lookup
                                  </Link>
                                  <Link
                                    to={`/tools?tool=ping&target=${encodeURIComponent(address.address)}`}
                                    className="inline-flex h-9 items-center rounded-control border border-border px-2.5 text-label font-medium text-primary hover:bg-background"
                                  >
                                    Ping
                                  </Link>
                                </>
                              ) : null}
                            </div>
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
              <Input
                label="Customer / downstream account"
                value={addressForm.customer_name ?? ''}
                onChange={(event) =>
                  setAddressForm((current) => ({
                    ...current,
                    customer_name: event.target.value,
                  }))
                }
              />
              <Input
                label="Allocation date"
                type="date"
                value={addressForm.allocation_date ?? ''}
                onChange={(event) =>
                  setAddressForm((current) => ({
                    ...current,
                    allocation_date: event.target.value,
                  }))
                }
              />
              <Input
                label="Expiry date"
                type="date"
                value={addressForm.expiry_date ?? ''}
                onChange={(event) =>
                  setAddressForm((current) => ({
                    ...current,
                    expiry_date: event.target.value,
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
                      if (
                        window.confirm(
                          `Release the address record for ${selectedAddress.address}? Its history will be preserved.`,
                        )
                      ) {
                        removeAddressMutation.mutate()
                      }
                    }}
                  >
                    Release record
                  </Button>
                ) : null}
              </div>
            </form>
          </Card>
        ) : null}

        {workspace === 'manager' ? <IpamManagerWorkspace prefixes={prefixes} /> : null}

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

        {workspace === 'monitoring' ? (
          <>
            <Card>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="flex items-center gap-2 text-subsection-title">
                    <Activity aria-hidden="true" className="size-5" />
                    Lease and utilization monitoring
                  </h2>
                  <p className="text-label text-muted">
                    Authenticated in-app checks of allocation expiry and prefix capacity. Data
                    refreshes every minute while this workspace is open.
                  </p>
                </div>
                <Button
                  variant="secondary"
                  onClick={() => void monitoringQuery.refetch()}
                  isLoading={monitoringQuery.isFetching}
                >
                  <RefreshCw aria-hidden="true" className="size-4" />
                  Refresh
                </Button>
              </div>
              <form
                className="mt-4 grid gap-2 sm:grid-cols-2 xl:grid-cols-5"
                onSubmit={(event) => {
                  event.preventDefault()
                  if (
                    activeMonitoringSettings.expiry_critical_days >
                    activeMonitoringSettings.expiry_warning_days
                  ) {
                    setError('Critical expiry days cannot exceed warning expiry days.')
                    return
                  }
                  setError(null)
                  monitoringSettingsMutation.mutate(activeMonitoringSettings)
                }}
              >
                <Input
                  label="Expiry warning (days)"
                  type="number"
                  min={1}
                  max={365}
                  value={activeMonitoringSettings.expiry_warning_days}
                  onChange={(event) =>
                    setMonitoringSettingsDraft((current) => ({
                      ...(current ?? activeMonitoringSettings),
                      expiry_warning_days: Number(event.target.value),
                    }))
                  }
                  required
                />
                <Input
                  label="Expiry critical (days)"
                  type="number"
                  min={1}
                  max={365}
                  value={activeMonitoringSettings.expiry_critical_days}
                  onChange={(event) =>
                    setMonitoringSettingsDraft((current) => ({
                      ...(current ?? activeMonitoringSettings),
                      expiry_critical_days: Number(event.target.value),
                    }))
                  }
                  required
                />
                <Input
                  label="Subnet utilization warning (%)"
                  type="number"
                  min={1}
                  max={100}
                  value={activeMonitoringSettings.subnet_utilization_warning_percent}
                  onChange={(event) =>
                    setMonitoringSettingsDraft((current) => ({
                      ...(current ?? activeMonitoringSettings),
                      subnet_utilization_warning_percent: Number(event.target.value),
                    }))
                  }
                  required
                />
                <Input
                  label="Address utilization warning (%)"
                  type="number"
                  min={1}
                  max={100}
                  value={activeMonitoringSettings.address_utilization_warning_percent}
                  onChange={(event) =>
                    setMonitoringSettingsDraft((current) => ({
                      ...(current ?? activeMonitoringSettings),
                      address_utilization_warning_percent: Number(event.target.value),
                    }))
                  }
                  required
                />
                <Input
                  label="Quarantine period (days)"
                  type="number"
                  min={1}
                  max={365}
                  value={activeMonitoringSettings.quarantine_days}
                  onChange={(event) =>
                    setMonitoringSettingsDraft((current) => ({
                      ...(current ?? activeMonitoringSettings),
                      quarantine_days: Number(event.target.value),
                    }))
                  }
                  required
                />
                <div className="flex items-end">
                  <Button
                    type="submit"
                    disabled={monitoringQuery.isLoading}
                    isLoading={monitoringSettingsMutation.isPending}
                  >
                    Save thresholds
                  </Button>
                </div>
              </form>
              {monitoringQuery.isError ? (
                <p role="alert" className="mt-3 text-body text-danger">
                  Could not load IPAM monitoring data: {monitoringQuery.error.message}
                </p>
              ) : null}
            </Card>
            <Card>
              <h2 className="mb-3 text-subsection-title">Current alerts</h2>
              <Table>
                <TableHead>
                  <TableRow>
                    <TableHeaderCell>Severity</TableHeaderCell>
                    <TableHeaderCell>Allocation</TableHeaderCell>
                    <TableHeaderCell>Customer</TableHeaderCell>
                    <TableHeaderCell>Alert</TableHeaderCell>
                    <TableHeaderCell>Action</TableHeaderCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {(monitoringQuery.data?.alerts ?? []).map((alert) => (
                    <TableRow key={`${alert.kind}-${alert.object_id}-${alert.prefix_id}`}>
                      <TableCell>
                        <Badge tone={alert.severity === 'critical' ? 'warning' : 'neutral'}>
                          {alert.severity}
                        </Badge>
                      </TableCell>
                      <TableCell className="font-mono">
                        {alert.address ?? alert.cidr}
                        {alert.address ? (
                          <div className="text-label text-muted">{alert.cidr}</div>
                        ) : null}
                      </TableCell>
                      <TableCell>{alert.customer_name ?? '—'}</TableCell>
                      <TableCell>
                        <div>{alert.title}</div>
                        <div className="text-label text-muted">{alert.detail}</div>
                      </TableCell>
                      <TableCell>
                        <Button
                          variant="secondary"
                          onClick={() => {
                            const prefix = prefixes.find((item) => item.id === alert.prefix_id)
                            if (prefix) openAddresses(prefix)
                          }}
                        >
                          View addresses
                        </Button>
                      </TableCell>
                    </TableRow>
                  ))}
                  {monitoringQuery.data?.alerts.length === 0 ? (
                    <TableRow>
                      <TableCell colSpan={5}>No expiry or utilization alerts.</TableCell>
                    </TableRow>
                  ) : null}
                  {monitoringQuery.isLoading ? (
                    <TableRow>
                      <TableCell colSpan={5}>Loading monitoring data…</TableCell>
                    </TableRow>
                  ) : null}
                </TableBody>
              </Table>
            </Card>
            <Card>
              <h2 className="mb-3 text-subsection-title">Prefix utilization</h2>
              <Table>
                <TableHead>
                  <TableRow>
                    <TableHeaderCell>Prefix</TableHeaderCell>
                    <TableHeaderCell>Customer</TableHeaderCell>
                    <TableHeaderCell>Subnets allocated</TableHeaderCell>
                    <TableHeaderCell>Subnet capacity</TableHeaderCell>
                    <TableHeaderCell>Recorded addresses</TableHeaderCell>
                    <TableHeaderCell>Address utilization</TableHeaderCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {(monitoringQuery.data?.utilization ?? []).map((item) => (
                    <TableRow key={item.prefix_id}>
                      <TableCell>
                        <div className="font-mono">{item.cidr}</div>
                        <div className="text-label text-muted">{item.name}</div>
                      </TableCell>
                      <TableCell>{item.customer_name ?? '—'}</TableCell>
                      <TableCell>
                        {item.child_prefix_count} ·{' '}
                        {BigInt(item.allocated_prefix_addresses).toLocaleString()} addresses
                      </TableCell>
                      <TableCell>{item.subnet_utilization_percent.toFixed(2)}%</TableCell>
                      <TableCell>
                        {item.recorded_addresses} / {BigInt(item.usable_addresses).toLocaleString()}
                      </TableCell>
                      <TableCell>{item.address_utilization_percent.toFixed(2)}%</TableCell>
                    </TableRow>
                  ))}
                  {monitoringQuery.data?.utilization.length === 0 ? (
                    <TableRow>
                      <TableCell colSpan={6}>Register a prefix to see utilization.</TableCell>
                    </TableRow>
                  ) : null}
                </TableBody>
              </Table>
            </Card>
          </>
        ) : null}

        {workspace === 'activity' ? (
          <Card>
            <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
              <div>
                <h2 className="flex items-center gap-2 text-subsection-title">
                  <History aria-hidden="true" className="size-5" />
                  IPAM change history
                </h2>
                <p className="text-label text-muted">
                  Durable record of prefix, subnet, address, and monitoring-threshold changes.
                </p>
              </div>
              <label className="flex flex-col gap-1 text-label">
                Filter by prefix
                <select
                  className={INPUT}
                  value={selectedPrefixId ?? ''}
                  onChange={(event) =>
                    setSelectedPrefixId(event.target.value ? Number(event.target.value) : null)
                  }
                >
                  <option value="">All prefixes</option>
                  {prefixes.map((prefix) => (
                    <option key={prefix.id} value={prefix.id}>
                      {prefix.cidr} · {prefix.name}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            <Table>
              <TableHead>
                <TableRow>
                  <TableHeaderCell>Time</TableHeaderCell>
                  <TableHeaderCell>Action</TableHeaderCell>
                  <TableHeaderCell>Prefix / address</TableHeaderCell>
                  <TableHeaderCell>Actor</TableHeaderCell>
                  <TableHeaderCell>Change details</TableHeaderCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {(auditQuery.data ?? []).map((event: IpamAuditEvent) => (
                  <TableRow key={event.id}>
                    <TableCell>{new Date(event.created_at).toLocaleString()}</TableCell>
                    <TableCell>{event.action.replaceAll('.', ' ')}</TableCell>
                    <TableCell className="font-mono">
                      {event.address ?? event.cidr ?? '—'}
                    </TableCell>
                    <TableCell>{event.actor}</TableCell>
                    <TableCell>
                      {event.before_json ||
                      event.after_json ||
                      Object.keys(event.detail_json).length ? (
                        <details>
                          <summary className="cursor-pointer text-primary">View snapshot</summary>
                          <pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap text-xs">
                            {JSON.stringify(
                              {
                                before: event.before_json,
                                after: event.after_json,
                                detail: event.detail_json,
                              },
                              null,
                              2,
                            )}
                          </pre>
                        </details>
                      ) : (
                        '—'
                      )}
                    </TableCell>
                  </TableRow>
                ))}
                {auditQuery.data?.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={5}>No IPAM changes recorded yet.</TableCell>
                  </TableRow>
                ) : null}
                {auditQuery.isLoading ? (
                  <TableRow>
                    <TableCell colSpan={5}>Loading IPAM history…</TableCell>
                  </TableRow>
                ) : null}
                {auditQuery.isError ? (
                  <TableRow>
                    <TableCell colSpan={5}>
                      Could not load IPAM history: {auditQuery.error.message}
                    </TableCell>
                  </TableRow>
                ) : null}
              </TableBody>
            </Table>
          </Card>
        ) : null}
      </div>
    </AppLayout>
  )
}
