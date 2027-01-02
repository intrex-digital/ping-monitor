import { useState } from 'react'
import type { FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Download, ExternalLink, FileUp, Network, Search } from 'lucide-react'
import { Link } from 'react-router-dom'

import {
  Badge,
  Button,
  Card,
  Input,
  QueryErrors,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from '@/components'
import { useTargets } from '@/features/targets/useTargets'
import {
  assignIpamPrefix,
  commitIpamImport,
  exportIpamApnicRegistry,
  exportIpamReport,
  fetchIpamAssignmentHistory,
  fetchIpamBlockReports,
  fetchIpamCustomers,
  fetchIpamImportBatches,
  fetchIpamRegistryBlocks,
  previewIpamImport,
  previewIpamMerge,
  previewIpamResize,
  previewIpamSplit,
  releaseIpamPrefix,
  saveIpamCustomer,
  saveIpamRegistryBlock,
  searchIpamAddress,
  summarizeIpamRoutes,
  undoIpamImport,
} from '@/services/ipam'
import type {
  IpamAssignment,
  IpamBlockReport,
  IpamCustomerInput,
  IpamImportPreview,
  IpamImportBatch,
  IpamOperationPreview,
  IpamPrefix,
  IpamRegistryBlock,
} from '@/services/ipam'

const INPUT = 'h-9 min-w-0 rounded-control border border-control-border bg-surface px-3 text-body'
const EMPTY_CUSTOMER: IpamCustomerInput = {
  name: '',
  code: '',
  primary_contact: '',
  email: '',
  abuse_email: '',
  phone: '',
  notes: '',
  active: true,
}
const EMPTY_REGISTRY = {
  source_type: 'apnic' as IpamRegistryBlock['source_type'],
  provider: '',
  contract_reference: '',
  netname: '',
  date_received: '',
  return_date: '',
  notes: '',
}
const DEFAULT_IMPORT_MAPPING = JSON.stringify(
  {
    cidr: 'CIDR',
    name: 'Name',
    vrf: 'VRF',
    source: 'Source',
    source_type: 'Source type',
    provider: 'Provider',
    contract_reference: 'Contract reference',
    netname: 'Netname',
    parent_cidr: 'Parent CIDR',
    customer: 'Customer',
    order_reference: 'Order reference',
    assignment_kind: 'Assignment kind',
    start_date: 'Start date',
    end_date: 'End date',
    allocation_date: 'Allocation date',
    expiry_date: 'Expiry date',
    status: 'Status',
    kind: 'Kind',
    description: 'Description',
  },
  null,
  2,
)

type ManagerTab =
  'customers' | 'assignments' | 'registry' | 'imports' | 'operations' | 'reports' | 'search'

function isOperationPreview(value: unknown): value is IpamOperationPreview {
  return (
    typeof value === 'object' &&
    value !== null &&
    'preview' in value &&
    (value as { preview: unknown }).preview === true
  )
}

function download(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

function assignmentLabel(assignment: IpamAssignment) {
  return assignment.status === 'active'
    ? 'Active'
    : assignment.status === 'cancelled'
      ? 'Cancelled'
      : `Released ${assignment.end_date ?? ''}`
}

export function IpamManagerWorkspace({ prefixes }: { prefixes: IpamPrefix[] }) {
  const queryClient = useQueryClient()
  const targetsQuery = useTargets()
  const targets = targetsQuery.data ?? []
  const [tab, setTab] = useState<ManagerTab>('customers')
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [customerId, setCustomerId] = useState<number | null>(null)
  const [customerForm, setCustomerForm] = useState<IpamCustomerInput>(EMPTY_CUSTOMER)
  const [registryPrefixId, setRegistryPrefixId] = useState('')
  const [registryForm, setRegistryForm] = useState(EMPTY_REGISTRY)
  const [assignmentRootId, setAssignmentRootId] = useState('')
  const [assignmentSubnetId, setAssignmentSubnetId] = useState('')
  const [assignmentPrefixId, setAssignmentPrefixId] = useState('')
  const [historyFilters, setHistoryFilters] = useState({
    customer_id: '',
    root_prefix_id: '',
    subnet_id: '',
    status: '',
    assignment_kind: '',
    search: '',
    start_date_from: '',
    start_date_to: '',
    end_date_from: '',
    end_date_to: '',
  })
  const [assignmentForm, setAssignmentForm] = useState({
    customer_id: '',
    target_id: '',
    assignment_kind: 'assignment' as IpamAssignment['assignment_kind'],
    order_reference: '',
    start_date: new Date().toISOString().slice(0, 10),
    notes: '',
  })
  const [releaseDate, setReleaseDate] = useState(new Date().toISOString().slice(0, 10))
  const [importFile, setImportFile] = useState<File | null>(null)
  const [mappingText, setMappingText] = useState(DEFAULT_IMPORT_MAPPING)
  const [importPreview, setImportPreview] = useState<IpamImportPreview | null>(null)
  const [operationPrefixId, setOperationPrefixId] = useState('')
  const [operationType, setOperationType] = useState<'split' | 'resize' | 'merge'>('split')
  const [newPrefixLength, setNewPrefixLength] = useState('')
  const [splitCount, setSplitCount] = useState('1')
  const [splitName, setSplitName] = useState('Subnet')
  const [mergePrefixIds, setMergePrefixIds] = useState('')
  const [mergeName, setMergeName] = useState('')
  const [operationPreview, setOperationPreview] = useState<IpamOperationPreview | null>(null)
  const [routeSummaryIds, setRouteSummaryIds] = useState('')
  const [routeSummary, setRouteSummary] = useState<string[] | null>(null)
  const [searchText, setSearchText] = useState('')
  const [searchResult, setSearchResult] = useState<Awaited<
    ReturnType<typeof searchIpamAddress>
  > | null>(null)

  const customersQuery = useQuery({
    queryKey: ['ipam-customers'],
    queryFn: () => fetchIpamCustomers(),
  })
  const activeCustomersQuery = useQuery({
    queryKey: ['ipam-customers-active'],
    queryFn: () => fetchIpamCustomers(true),
    enabled: tab === 'assignments',
  })
  const registryQuery = useQuery({
    queryKey: ['ipam-registry-blocks'],
    queryFn: fetchIpamRegistryBlocks,
    enabled: tab === 'registry',
  })
  const reportsQuery = useQuery({
    queryKey: ['ipam-block-reports'],
    queryFn: fetchIpamBlockReports,
    enabled: tab === 'reports',
  })
  const importBatchesQuery = useQuery({
    queryKey: ['ipam-import-batches'],
    queryFn: fetchIpamImportBatches,
    enabled: tab === 'imports',
  })
  const assignmentsQuery = useQuery({
    queryKey: ['ipam-assignments', historyFilters],
    queryFn: () =>
      fetchIpamAssignmentHistory({
        customer_id: historyFilters.customer_id ? Number(historyFilters.customer_id) : undefined,
        root_prefix_id: historyFilters.root_prefix_id
          ? Number(historyFilters.root_prefix_id)
          : undefined,
        subnet_id: historyFilters.subnet_id ? Number(historyFilters.subnet_id) : undefined,
        status: historyFilters.status as 'active' | 'released' | 'cancelled' | undefined,
        assignment_kind: historyFilters.assignment_kind as
          'assignment' | 'sub-allocation' | undefined,
        search: historyFilters.search || undefined,
        start_date_from: historyFilters.start_date_from || undefined,
        start_date_to: historyFilters.start_date_to || undefined,
        end_date_from: historyFilters.end_date_from || undefined,
        end_date_to: historyFilters.end_date_to || undefined,
      }),
    enabled: tab === 'assignments',
  })
  const activeAssignmentsQuery = useQuery({
    queryKey: ['ipam-active-assignment-prefixes'],
    queryFn: () => fetchIpamAssignmentHistory({ status: 'active' }),
    enabled: tab === 'assignments',
  })

  const refreshManagerData = () => {
    void queryClient.invalidateQueries({ queryKey: ['ipam-prefixes'] })
    void queryClient.invalidateQueries({ queryKey: ['ipam-customers'] })
    void queryClient.invalidateQueries({ queryKey: ['ipam-customers-active'] })
    void queryClient.invalidateQueries({ queryKey: ['ipam-assignments'] })
    void queryClient.invalidateQueries({ queryKey: ['ipam-active-assignment-prefixes'] })
    void queryClient.invalidateQueries({ queryKey: ['ipam-registry-blocks'] })
    void queryClient.invalidateQueries({ queryKey: ['ipam-monitoring'] })
    void queryClient.invalidateQueries({ queryKey: ['ipam-audit-events'] })
  }

  const activeAssignmentPrefixIds = new Set(
    (activeAssignmentsQuery.data ?? []).map((assignment) => assignment.prefix_id),
  )

  const customerMutation = useMutation({
    mutationFn: () => saveIpamCustomer(customerForm, customerId ?? undefined),
    onSuccess: (customer) => {
      setCustomerId(customer.id)
      setCustomerForm({
        name: customer.name,
        code: customer.code ?? '',
        primary_contact: customer.primary_contact ?? '',
        email: customer.email ?? '',
        abuse_email: customer.abuse_email ?? '',
        phone: customer.phone ?? '',
        notes: customer.notes ?? '',
        active: customer.active,
      })
      setNotice(`Saved customer ${customer.name}.`)
      setError(null)
      refreshManagerData()
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const registryMutation = useMutation({
    mutationFn: () => {
      if (!registryPrefixId) throw new Error('Select a root allocation block.')
      return saveIpamRegistryBlock(Number(registryPrefixId), {
        ...registryForm,
        provider: registryForm.provider || null,
        contract_reference: registryForm.contract_reference || null,
        netname: registryForm.netname || null,
        date_received: registryForm.date_received || null,
        return_date: registryForm.return_date || null,
        notes: registryForm.notes || null,
      })
    },
    onSuccess: (block) => {
      setNotice(`Saved source details for ${block.cidr}.`)
      setError(null)
      void queryClient.invalidateQueries({ queryKey: ['ipam-registry-blocks'] })
      void queryClient.invalidateQueries({ queryKey: ['ipam-block-reports'] })
      void queryClient.invalidateQueries({ queryKey: ['ipam-audit-events'] })
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const assignmentMutation = useMutation({
    mutationFn: () => {
      if (!assignmentPrefixId || !assignmentForm.customer_id) {
        throw new Error('Select a prefix and an active customer.')
      }
      return assignIpamPrefix(Number(assignmentPrefixId), {
        customer_id: Number(assignmentForm.customer_id),
        target_id: assignmentForm.target_id ? Number(assignmentForm.target_id) : null,
        assignment_kind: assignmentForm.assignment_kind,
        order_reference: assignmentForm.order_reference || null,
        start_date: assignmentForm.start_date,
        notes: assignmentForm.notes || null,
      })
    },
    onSuccess: (assignment) => {
      setNotice(
        `Assigned ${prefixes.find((prefix) => prefix.id === assignment.prefix_id)?.cidr ?? 'prefix'} to ${assignment.customer_name}.`,
      )
      setError(null)
      setAssignmentForm((current) => ({ ...current, order_reference: '', notes: '' }))
      refreshManagerData()
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const releaseMutation = useMutation({
    mutationFn: (prefixId: number) => releaseIpamPrefix(prefixId, releaseDate),
    onSuccess: (prefix) => {
      setNotice(
        `${prefix.cidr} entered quarantine until ${prefix.quarantine_until ?? 'the configured date'}.`,
      )
      setError(null)
      refreshManagerData()
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const importPreviewMutation = useMutation({
    mutationFn: () => {
      if (!importFile) throw new Error('Choose a CSV, TSV, text, or spreadsheet file.')
      const parsed: unknown = JSON.parse(mappingText)
      if (parsed === null || typeof parsed !== 'object' || Array.isArray(parsed)) {
        throw new Error('Column mapping must be a JSON object mapping IPAM fields to file headers.')
      }
      return previewIpamImport(importFile, parsed as Record<string, string>)
    },
    onSuccess: (preview) => {
      setImportPreview(preview)
      setError(null)
      setNotice(`Preview created: ${preview.row_count} rows, ${preview.error_count} row error(s).`)
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const importCommitMutation = useMutation({
    mutationFn: () => {
      if (!importPreview) throw new Error('Preview an import before committing.')
      const skippedRows = importPreview.rows
        .filter((row) => !row.valid)
        .map((row) => row.row_number)
      return commitIpamImport(importPreview.batch_id, skippedRows)
    },
    onSuccess: () => {
      setNotice('Import committed. Review the created prefixes and audit history.')
      setImportPreview(null)
      setImportFile(null)
      setError(null)
      refreshManagerData()
      void queryClient.invalidateQueries({ queryKey: ['ipam-import-batches'] })
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const importUndoMutation = useMutation({
    mutationFn: undoIpamImport,
    onSuccess: (batch) => {
      setNotice(
        `Import batch ${batch.id} was undone; imported prefixes were retired with history preserved.`,
      )
      setError(null)
      refreshManagerData()
      void queryClient.invalidateQueries({ queryKey: ['ipam-import-batches'] })
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const searchMutation = useMutation({
    mutationFn: () => searchIpamAddress(searchText.trim()),
    onSuccess: (result) => {
      setSearchResult(result)
      setError(null)
    },
    onError: (cause: Error) => {
      setSearchResult(null)
      setError(cause.message)
    },
  })

  async function runOperation(preview: boolean) {
    try {
      setError(null)
      let result: unknown
      if (operationType === 'split') {
        if (!operationPrefixId) throw new Error('Choose a parent prefix.')
        if (!splitName.trim()) throw new Error('Enter a subnet name.')
        result = await previewIpamSplit(
          Number(operationPrefixId),
          {
            new_prefix: Number(newPrefixLength),
            count: Number(splitCount),
            name_prefix: splitName.trim(),
          },
          preview,
        )
      } else if (operationType === 'resize') {
        if (!operationPrefixId) throw new Error('Choose a prefix to resize.')
        result = await previewIpamResize(
          Number(operationPrefixId),
          Number(newPrefixLength),
          preview,
        )
      } else {
        const ids = mergePrefixIds
          .split(',')
          .map((value) => Number(value.trim()))
          .filter((value) => Number.isInteger(value) && value > 0)
        if (ids.length < 2) throw new Error('Enter at least two prefix IDs separated by commas.')
        result = await previewIpamMerge(ids, mergeName.trim(), preview)
      }
      if (preview) {
        if (!isOperationPreview(result))
          throw new Error('The server did not return an operation preview.')
        setOperationPreview(result)
        setNotice('Review the exact CIDRs and warnings before confirming the operation.')
      } else {
        setOperationPreview(null)
        setNotice('Prefix operation completed.')
        refreshManagerData()
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not complete the IPAM operation.')
    }
  }

  async function runRouteSummary(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    try {
      const ids = routeSummaryIds
        .split(',')
        .map((value) => Number(value.trim()))
        .filter((value) => Number.isInteger(value) && value > 0)
      const result = await summarizeIpamRoutes(ids)
      setRouteSummary(result.routes)
      setError(null)
    } catch (cause) {
      setRouteSummary(null)
      setError(cause instanceof Error ? cause.message : 'Could not summarize routes.')
    }
  }

  const tabs: Array<{ id: ManagerTab; label: string }> = [
    { id: 'customers', label: 'Customers' },
    { id: 'assignments', label: 'Assignments' },
    { id: 'operations', label: 'Prefix operations' },
    { id: 'reports', label: 'Reports' },
    { id: 'search', label: 'IP search' },
  ]

  return (
    <div className="flex flex-col gap-3">
      <QueryErrors
        items={[
          {
            resource: 'targets',
            isError: targetsQuery.isError,
            error: targetsQuery.error,
            onRetry: () => void targetsQuery.refetch(),
          },
          {
            resource: 'customers',
            isError: customersQuery.isError,
            error: customersQuery.error,
            onRetry: () => void customersQuery.refetch(),
          },
          {
            resource: 'active customers',
            isError: activeCustomersQuery.isError,
            error: activeCustomersQuery.error,
            onRetry: () => void activeCustomersQuery.refetch(),
          },
          {
            resource: 'registry blocks',
            isError: registryQuery.isError,
            error: registryQuery.error,
            onRetry: () => void registryQuery.refetch(),
          },
          {
            resource: 'allocation reports',
            isError: reportsQuery.isError,
            error: reportsQuery.error,
            onRetry: () => void reportsQuery.refetch(),
          },
          {
            resource: 'import batches',
            isError: importBatchesQuery.isError,
            error: importBatchesQuery.error,
            onRetry: () => void importBatchesQuery.refetch(),
          },
          {
            resource: 'assignments',
            isError: assignmentsQuery.isError,
            error: assignmentsQuery.error,
            onRetry: () => void assignmentsQuery.refetch(),
          },
        ]}
      />
      <Card>
        <h2 className="text-subsection-title">ISP allocation manager</h2>
        <p className="mt-1 text-label text-muted">
          Maintain upstream provenance, customer assignments, lifecycle history, safe prefix
          operations, and allocation reports. IANA data remains reference-only.
        </p>
        <div className="mt-3 flex flex-wrap gap-2" role="tablist" aria-label="IPAM manager">
          {tabs.map((item) => (
            <Button
              key={item.id}
              role="tab"
              aria-selected={tab === item.id}
              variant={tab === item.id ? 'primary' : 'secondary'}
              onClick={() => {
                setTab(item.id)
                setError(null)
                setNotice(null)
              }}
            >
              {item.label}
            </Button>
          ))}
        </div>
      </Card>

      {error ? (
        <div
          role="alert"
          className="rounded-control border border-danger/40 bg-surface p-3 text-body"
        >
          {error}
        </div>
      ) : null}
      {notice ? (
        <div
          role="status"
          className="rounded-control border border-border bg-surface p-3 text-body"
        >
          {notice}
        </div>
      ) : null}

      {tab === 'customers' ? (
        <div className="grid gap-3 xl:grid-cols-[minmax(0,1fr)_minmax(0,2fr)]">
          <Card>
            <h3 className="mb-3 text-subsection-title">
              {customerId ? 'Edit customer' : 'Add customer'}
            </h3>
            <form
              className="grid gap-2"
              onSubmit={(event) => {
                event.preventDefault()
                customerMutation.mutate()
              }}
            >
              <Input
                label="Customer name"
                required
                value={customerForm.name}
                onChange={(event) =>
                  setCustomerForm((current) => ({ ...current, name: event.target.value }))
                }
              />
              <Input
                label="Account code"
                value={customerForm.code ?? ''}
                onChange={(event) =>
                  setCustomerForm((current) => ({ ...current, code: event.target.value }))
                }
              />
              <Input
                label="Primary contact"
                value={customerForm.primary_contact ?? ''}
                onChange={(event) =>
                  setCustomerForm((current) => ({
                    ...current,
                    primary_contact: event.target.value,
                  }))
                }
              />
              <Input
                label="Contact email"
                type="email"
                value={customerForm.email ?? ''}
                onChange={(event) =>
                  setCustomerForm((current) => ({ ...current, email: event.target.value }))
                }
              />
              <Input
                label="Abuse contact"
                type="email"
                value={customerForm.abuse_email ?? ''}
                onChange={(event) =>
                  setCustomerForm((current) => ({ ...current, abuse_email: event.target.value }))
                }
              />
              <Input
                label="Phone"
                value={customerForm.phone ?? ''}
                onChange={(event) =>
                  setCustomerForm((current) => ({ ...current, phone: event.target.value }))
                }
              />
              <label className="flex items-center gap-2 text-label">
                <input
                  type="checkbox"
                  checked={customerForm.active}
                  onChange={(event) =>
                    setCustomerForm((current) => ({ ...current, active: event.target.checked }))
                  }
                />
                Active customer
              </label>
              <label className="flex flex-col gap-1 text-label">
                Notes
                <textarea
                  className="min-h-20 rounded-control border border-control-border bg-surface p-2 text-body"
                  value={customerForm.notes ?? ''}
                  onChange={(event) =>
                    setCustomerForm((current) => ({ ...current, notes: event.target.value }))
                  }
                />
              </label>
              <div className="flex gap-2">
                <Button type="submit" isLoading={customerMutation.isPending}>
                  {customerId ? 'Save customer' : 'Create customer'}
                </Button>
                {customerId ? (
                  <Button
                    variant="secondary"
                    onClick={() => {
                      setCustomerId(null)
                      setCustomerForm(EMPTY_CUSTOMER)
                    }}
                  >
                    New customer
                  </Button>
                ) : null}
              </div>
            </form>
          </Card>
          <Card>
            <h3 className="mb-3 text-subsection-title">Customer directory</h3>
            <Table>
              <TableHead>
                <TableRow>
                  <TableHeaderCell>Customer</TableHeaderCell>
                  <TableHeaderCell>Contacts</TableHeaderCell>
                  <TableHeaderCell>Status</TableHeaderCell>
                  <TableHeaderCell>Action</TableHeaderCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {(customersQuery.data ?? []).map((customer) => (
                  <TableRow key={customer.id}>
                    <TableCell>
                      {customer.name}
                      <div className="text-label text-muted">
                        {customer.code ?? 'No account code'}
                      </div>
                    </TableCell>
                    <TableCell>
                      {customer.primary_contact ?? '—'}
                      <div className="text-label text-muted">
                        {customer.email ?? 'No email'}
                        {customer.abuse_email ? ` · Abuse: ${customer.abuse_email}` : ''}
                      </div>
                    </TableCell>
                    <TableCell>
                      <Badge tone={customer.active ? 'up' : 'neutral'}>
                        {customer.active ? 'Active' : 'Inactive'}
                      </Badge>
                    </TableCell>
                    <TableCell>
                      <Button
                        variant="secondary"
                        onClick={() => {
                          setCustomerId(customer.id)
                          setCustomerForm({
                            name: customer.name,
                            code: customer.code ?? '',
                            primary_contact: customer.primary_contact ?? '',
                            email: customer.email ?? '',
                            abuse_email: customer.abuse_email ?? '',
                            phone: customer.phone ?? '',
                            notes: customer.notes ?? '',
                            active: customer.active,
                          })
                        }}
                      >
                        Edit
                      </Button>
                    </TableCell>
                  </TableRow>
                ))}
                {customersQuery.data?.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={4}>No customers recorded yet.</TableCell>
                  </TableRow>
                ) : null}
              </TableBody>
            </Table>
          </Card>
        </div>
      ) : null}

      {tab === 'assignments' ? (
        <>
          <Card>
            <h3 className="mb-3 text-subsection-title">Assign a prefix to a customer</h3>
            <form
              className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4"
              onSubmit={(event) => {
                event.preventDefault()
                assignmentMutation.mutate()
              }}
            >
              <label className="flex flex-col gap-1 text-label">
                Prefix
                <select
                  className={INPUT}
                  required
                  value={assignmentRootId}
                  onChange={(event) => {
                    setAssignmentRootId(event.target.value)
                    setAssignmentSubnetId('')
                    setAssignmentPrefixId(event.target.value)
                  }}
                >
                  <option value="">Select a root managed prefix</option>
                  {prefixes
                    .filter((prefix) => prefix.parent_id === null && prefix.status !== 'quarantine')
                    .map((prefix) => (
                      <option
                        key={prefix.id}
                        value={prefix.id}
                        disabled={activeAssignmentPrefixIds.has(prefix.id)}
                      >
                        {prefix.cidr} · {prefix.name}
                      </option>
                    ))}
                </select>
              </label>
              <label className="flex flex-col gap-1 text-label">
                Subnet
                <select
                  className={INPUT}
                  value={assignmentSubnetId}
                  disabled={!assignmentRootId}
                  onChange={(event) => {
                    setAssignmentSubnetId(event.target.value)
                    setAssignmentPrefixId(event.target.value || assignmentRootId)
                  }}
                >
                  <option
                    value=""
                    disabled={
                      assignmentRootId !== '' &&
                      activeAssignmentPrefixIds.has(Number(assignmentRootId))
                    }
                  >
                    Use the root prefix
                  </option>
                  {assignmentRootId
                    ? prefixes
                        .filter(
                          (prefix) =>
                            prefix.parent_id !== null &&
                            prefix.status !== 'quarantine' &&
                            (function isDescendant(prefix: IpamPrefix): boolean {
                              let parentId = prefix.parent_id
                              while (parentId !== null) {
                                if (parentId === Number(assignmentRootId)) return true
                                parentId =
                                  prefixes.find((item) => item.id === parentId)?.parent_id ?? null
                              }
                              return false
                            })(prefix),
                        )
                        .map((prefix) => (
                          <option
                            key={prefix.id}
                            value={prefix.id}
                            disabled={activeAssignmentPrefixIds.has(prefix.id)}
                          >
                            {prefix.cidr} · {prefix.name}
                          </option>
                        ))
                    : null}
                </select>
              </label>
              <label className="flex flex-col gap-1 text-label">
                Customer
                <select
                  className={INPUT}
                  required
                  value={assignmentForm.customer_id}
                  onChange={(event) =>
                    setAssignmentForm((current) => ({
                      ...current,
                      customer_id: event.target.value,
                    }))
                  }
                >
                  <option value="">Select active customer</option>
                  {(activeCustomersQuery.data ?? []).map((customer) => (
                    <option key={customer.id} value={customer.id}>
                      {customer.name}
                      {customer.code ? ` · ${customer.code}` : ''}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex flex-col gap-1 text-label">
                Assignment type
                <select
                  className={INPUT}
                  value={assignmentForm.assignment_kind}
                  onChange={(event) =>
                    setAssignmentForm((current) => ({
                      ...current,
                      assignment_kind: event.target.value as IpamAssignment['assignment_kind'],
                    }))
                  }
                >
                  <option value="assignment">Customer assignment</option>
                  <option value="sub-allocation">Sub-allocation</option>
                </select>
              </label>
              <label className="flex flex-col gap-1 text-label">
                Monitoring target
                <select
                  className={INPUT}
                  value={assignmentForm.target_id}
                  onChange={(event) =>
                    setAssignmentForm((current) => ({ ...current, target_id: event.target.value }))
                  }
                >
                  <option value="">No linked gateway</option>
                  {targets.map((target) => (
                    <option key={target.id} value={target.id}>
                      {target.name} · {target.host_or_ip}
                    </option>
                  ))}
                </select>
              </label>
              <Input
                label="Order / ticket reference"
                value={assignmentForm.order_reference}
                onChange={(event) =>
                  setAssignmentForm((current) => ({
                    ...current,
                    order_reference: event.target.value,
                  }))
                }
              />
              <Input
                label="Assignment start date"
                type="date"
                required
                value={assignmentForm.start_date}
                onChange={(event) =>
                  setAssignmentForm((current) => ({ ...current, start_date: event.target.value }))
                }
              />
              <Input
                label="Assignment notes"
                value={assignmentForm.notes}
                onChange={(event) =>
                  setAssignmentForm((current) => ({ ...current, notes: event.target.value }))
                }
              />
              <div className="flex items-end">
                <Button type="submit" isLoading={assignmentMutation.isPending}>
                  Assign prefix
                </Button>
              </div>
            </form>
            <p className="mt-2 text-label text-muted">
              The selected monitoring target links the customer gateway to the existing monitoring
              inventory. Release preserves assignment history and starts the configured quarantine
              period.
            </p>
          </Card>
          <Card>
            <div className="mb-3 flex flex-wrap items-end justify-between gap-2">
              <div>
                <h3 className="text-subsection-title">Assignment history</h3>
                <p className="text-label text-muted">
                  Active and released customer allocations for the selected prefix.
                </p>
              </div>
              <Input
                label="Release date"
                type="date"
                value={releaseDate}
                onChange={(event) => setReleaseDate(event.target.value)}
              />
            </div>
            <div className="mb-3 grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
              <label className="flex flex-col gap-1 text-label">
                Customer
                <select
                  className={INPUT}
                  value={historyFilters.customer_id}
                  onChange={(event) =>
                    setHistoryFilters((current) => ({
                      ...current,
                      customer_id: event.target.value,
                    }))
                  }
                >
                  <option value="">All customers</option>
                  {(customersQuery.data ?? []).map((customer) => (
                    <option key={customer.id} value={customer.id}>
                      {customer.name}
                      {customer.code ? ` · ${customer.code}` : ''}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex flex-col gap-1 text-label">
                Exact root prefix
                <select
                  className={INPUT}
                  value={historyFilters.root_prefix_id}
                  onChange={(event) =>
                    setHistoryFilters((current) => ({
                      ...current,
                      root_prefix_id: event.target.value,
                      subnet_id: '',
                    }))
                  }
                >
                  <option value="">Any root prefix</option>
                  {prefixes
                    .filter((prefix) => prefix.parent_id === null)
                    .map((prefix) => (
                      <option key={prefix.id} value={prefix.id}>
                        {prefix.cidr} · {prefix.name}
                      </option>
                    ))}
                </select>
              </label>
              <label className="flex flex-col gap-1 text-label">
                Exact subnet
                <select
                  className={INPUT}
                  value={historyFilters.subnet_id}
                  onChange={(event) =>
                    setHistoryFilters((current) => ({
                      ...current,
                      subnet_id: event.target.value,
                    }))
                  }
                >
                  <option value="">Any subnet</option>
                  {prefixes
                    .filter(
                      (prefix) =>
                        prefix.parent_id !== null &&
                        (!historyFilters.root_prefix_id ||
                          (function isDescendant(prefix: IpamPrefix): boolean {
                            let parentId = prefix.parent_id
                            while (parentId !== null) {
                              if (parentId === Number(historyFilters.root_prefix_id)) return true
                              parentId =
                                prefixes.find((item) => item.id === parentId)?.parent_id ?? null
                            }
                            return false
                          })(prefix)),
                    )
                    .map((prefix) => (
                      <option key={prefix.id} value={prefix.id}>
                        {prefix.cidr} · {prefix.name}
                      </option>
                    ))}
                </select>
              </label>
              <label className="flex flex-col gap-1 text-label">
                Status
                <select
                  className={INPUT}
                  value={historyFilters.status}
                  onChange={(event) =>
                    setHistoryFilters((current) => ({ ...current, status: event.target.value }))
                  }
                >
                  <option value="">Any status</option>
                  <option value="active">Active</option>
                  <option value="released">Released</option>
                  <option value="cancelled">Cancelled</option>
                </select>
              </label>
              <label className="flex flex-col gap-1 text-label">
                Assignment type
                <select
                  className={INPUT}
                  value={historyFilters.assignment_kind}
                  onChange={(event) =>
                    setHistoryFilters((current) => ({
                      ...current,
                      assignment_kind: event.target.value,
                    }))
                  }
                >
                  <option value="">Any type</option>
                  <option value="assignment">Customer assignment</option>
                  <option value="sub-allocation">Sub-allocation</option>
                </select>
              </label>
              <Input
                label="Search customer / order / reference / prefix"
                value={historyFilters.search}
                onChange={(event) =>
                  setHistoryFilters((current) => ({ ...current, search: event.target.value }))
                }
              />
              <Input
                label="Start date from"
                type="date"
                value={historyFilters.start_date_from}
                onChange={(event) =>
                  setHistoryFilters((current) => ({
                    ...current,
                    start_date_from: event.target.value,
                  }))
                }
              />
              <Input
                label="Start date to"
                type="date"
                value={historyFilters.start_date_to}
                onChange={(event) =>
                  setHistoryFilters((current) => ({
                    ...current,
                    start_date_to: event.target.value,
                  }))
                }
              />
              <Input
                label="End date from"
                type="date"
                value={historyFilters.end_date_from}
                onChange={(event) =>
                  setHistoryFilters((current) => ({
                    ...current,
                    end_date_from: event.target.value,
                  }))
                }
              />
              <Input
                label="End date to"
                type="date"
                value={historyFilters.end_date_to}
                onChange={(event) =>
                  setHistoryFilters((current) => ({
                    ...current,
                    end_date_to: event.target.value,
                  }))
                }
              />
              <div className="flex items-end">
                <Button
                  variant="secondary"
                  onClick={() =>
                    setHistoryFilters({
                      customer_id: '',
                      root_prefix_id: '',
                      subnet_id: '',
                      status: '',
                      assignment_kind: '',
                      search: '',
                      start_date_from: '',
                      start_date_to: '',
                      end_date_from: '',
                      end_date_to: '',
                    })
                  }
                >
                  Clear filters
                </Button>
              </div>
            </div>
            <Table>
              <TableHead>
                <TableRow>
                  <TableHeaderCell>Customer</TableHeaderCell>
                  <TableHeaderCell>Prefix</TableHeaderCell>
                  <TableHeaderCell>Type / order</TableHeaderCell>
                  <TableHeaderCell>Start / end</TableHeaderCell>
                  <TableHeaderCell>Gateway</TableHeaderCell>
                  <TableHeaderCell>Status</TableHeaderCell>
                  <TableHeaderCell>Action</TableHeaderCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {(assignmentsQuery.data ?? []).map((assignment) => (
                  <TableRow key={assignment.id}>
                    <TableCell>
                      {assignment.customer_name}
                      <div className="text-label text-muted">{assignment.customer_code ?? ''}</div>
                    </TableCell>
                    <TableCell>
                      {prefixes.find((prefix) => prefix.id === assignment.prefix_id)?.cidr ?? '—'}
                      <div className="text-label text-muted">
                        {prefixes.find((prefix) => prefix.id === assignment.prefix_id)?.name ?? ''}
                      </div>
                    </TableCell>
                    <TableCell>
                      {assignment.assignment_kind}
                      <div className="text-label text-muted">
                        {assignment.order_reference ?? 'No reference'}
                      </div>
                    </TableCell>
                    <TableCell>
                      {assignment.start_date}
                      <div className="text-label text-muted">
                        {assignment.end_date ?? 'No end date'}
                      </div>
                    </TableCell>
                    <TableCell>
                      {targets.find((target) => target.id === assignment.target_id)?.name ?? '—'}
                    </TableCell>
                    <TableCell>
                      <Badge tone={assignment.status === 'active' ? 'up' : 'neutral'}>
                        {assignmentLabel(assignment)}
                      </Badge>
                    </TableCell>
                    <TableCell>
                      {assignment.status === 'active' ? (
                        <Button
                          variant="secondary"
                          isLoading={releaseMutation.isPending}
                          onClick={() => {
                            const prefix = prefixes.find((item) => item.id === assignment.prefix_id)
                            if (
                              prefix &&
                              window.confirm(
                                `Release ${prefix.cidr} from ${assignment.customer_name} and start quarantine?`,
                              )
                            )
                              releaseMutation.mutate(prefix.id)
                          }}
                        >
                          Release
                        </Button>
                      ) : (
                        '—'
                      )}
                    </TableCell>
                  </TableRow>
                ))}
                {assignmentsQuery.data?.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={7}>No assignment history matches these filters.</TableCell>
                  </TableRow>
                ) : null}
              </TableBody>
            </Table>
          </Card>
        </>
      ) : null}

      {tab === 'registry' ? (
        <>
          <Card>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h3 className="text-subsection-title">Upstream and APNIC provenance</h3>
                <p className="max-w-3xl text-label text-muted">
                  Record source ownership against root allocation blocks. APNIC records are
                  source/provenance information; upstream leases can include contract and mandatory
                  return dates.
                </p>
              </div>
              <Button
                variant="secondary"
                onClick={() =>
                  void exportIpamApnicRegistry()
                    .then((blob) => download(blob, 'pulsemonitor-apnic-draft.pdf'))
                    .catch((cause: Error) => setError(cause.message))
                }
              >
                <Download aria-hidden="true" className="size-4" />
                Export APNIC draft PDF
              </Button>
            </div>
            <form
              className="mt-3 grid gap-2 sm:grid-cols-2 xl:grid-cols-4"
              onSubmit={(event) => {
                event.preventDefault()
                registryMutation.mutate()
              }}
            >
              <label className="flex flex-col gap-1 text-label">
                Root prefix
                <select
                  className={INPUT}
                  required
                  value={registryPrefixId}
                  onChange={(event) => {
                    const id = event.target.value
                    setRegistryPrefixId(id)
                    const block = (registryQuery.data ?? []).find(
                      (item) => item.prefix_id === Number(id),
                    )
                    setRegistryForm(
                      block
                        ? {
                            source_type: block.source_type,
                            provider: block.provider ?? '',
                            contract_reference: block.contract_reference ?? '',
                            netname: block.netname ?? '',
                            date_received: block.date_received ?? '',
                            return_date: block.return_date ?? '',
                            notes: block.notes ?? '',
                          }
                        : EMPTY_REGISTRY,
                    )
                  }}
                >
                  <option value="">Select root allocation</option>
                  {prefixes
                    .filter((prefix) => prefix.parent_id === null)
                    .map((prefix) => (
                      <option key={prefix.id} value={prefix.id}>
                        {prefix.cidr} · {prefix.name}
                      </option>
                    ))}
                </select>
              </label>
              <label className="flex flex-col gap-1 text-label">
                Source type
                <select
                  className={INPUT}
                  value={registryForm.source_type}
                  onChange={(event) =>
                    setRegistryForm((current) => ({
                      ...current,
                      source_type: event.target.value as IpamRegistryBlock['source_type'],
                    }))
                  }
                >
                  <option value="apnic">APNIC</option>
                  <option value="upstream">Upstream provider</option>
                  <option value="other">Other</option>
                </select>
              </label>
              <Input
                label="Provider / RIR"
                value={registryForm.provider}
                onChange={(event) =>
                  setRegistryForm((current) => ({ ...current, provider: event.target.value }))
                }
              />
              <Input
                label="Contract reference"
                value={registryForm.contract_reference}
                onChange={(event) =>
                  setRegistryForm((current) => ({
                    ...current,
                    contract_reference: event.target.value,
                  }))
                }
              />
              <Input
                label="Registry netname"
                value={registryForm.netname}
                onChange={(event) =>
                  setRegistryForm((current) => ({ ...current, netname: event.target.value }))
                }
              />
              <Input
                label="Date received"
                type="date"
                value={registryForm.date_received}
                onChange={(event) =>
                  setRegistryForm((current) => ({ ...current, date_received: event.target.value }))
                }
              />
              <Input
                label="Mandatory return date"
                type="date"
                value={registryForm.return_date}
                onChange={(event) =>
                  setRegistryForm((current) => ({ ...current, return_date: event.target.value }))
                }
              />
              <Input
                label="Notes"
                value={registryForm.notes}
                onChange={(event) =>
                  setRegistryForm((current) => ({ ...current, notes: event.target.value }))
                }
              />
              <div className="flex items-end">
                <Button type="submit" isLoading={registryMutation.isPending}>
                  Save source details
                </Button>
              </div>
            </form>
          </Card>
          <Card>
            <Table>
              <TableHead>
                <TableRow>
                  <TableHeaderCell>Source block</TableHeaderCell>
                  <TableHeaderCell>Registry / provider</TableHeaderCell>
                  <TableHeaderCell>Contract</TableHeaderCell>
                  <TableHeaderCell>Received / return</TableHeaderCell>
                  <TableHeaderCell>Whois / BGP</TableHeaderCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {(registryQuery.data ?? []).map((block) => (
                  <TableRow key={block.id}>
                    <TableCell className="font-mono">
                      {block.cidr}
                      <div className="text-label text-muted">{block.prefix_name}</div>
                    </TableCell>
                    <TableCell>
                      {block.source_type.toUpperCase()} · {block.provider ?? '—'}
                      <div className="text-label text-muted">{block.netname ?? 'No netname'}</div>
                    </TableCell>
                    <TableCell>{block.contract_reference ?? '—'}</TableCell>
                    <TableCell>
                      {block.date_received ?? '—'}
                      <div className="text-label text-muted">
                        Return: {block.return_date ?? 'Not set'}
                      </div>
                    </TableCell>
                    <TableCell className="whitespace-nowrap">
                      <a
                        className="text-primary underline"
                        href={`https://wq.apnic.net/static/search.html?query=${encodeURIComponent(block.cidr)}`}
                        target="_blank"
                        rel="noreferrer"
                      >
                        Whois <ExternalLink aria-hidden="true" className="inline size-3" />
                      </a>
                      {' · '}
                      <a
                        className="text-primary underline"
                        href={`https://bgp.tools/prefix/${encodeURIComponent(block.cidr)}`}
                        target="_blank"
                        rel="noreferrer"
                      >
                        BGP
                      </a>
                    </TableCell>
                  </TableRow>
                ))}
                {registryQuery.data?.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={5}>
                      No source blocks registered yet. Add provenance above.
                    </TableCell>
                  </TableRow>
                ) : null}
              </TableBody>
            </Table>
          </Card>
        </>
      ) : null}

      {tab === 'imports' ? (
        <>
          <Card>
            <h3 className="text-subsection-title">Preview and validate an inventory import</h3>
            <p className="mt-1 text-label text-muted">
              Import is staged. Review row-level errors before committing; the server enforces
              upload, row, column, and workbook expansion limits.
            </p>
            <form
              className="mt-3 grid gap-3 xl:grid-cols-2"
              onSubmit={(event) => {
                event.preventDefault()
                importPreviewMutation.mutate()
              }}
            >
              <label className="flex flex-col gap-1 text-label">
                CSV / TSV / TXT / XLS / XLSX / ODS file
                <input
                  className={INPUT}
                  type="file"
                  accept=".csv,.tsv,.txt,.xls,.xlsx,.ods"
                  onChange={(event) => {
                    setImportFile(event.target.files?.[0] ?? null)
                    setImportPreview(null)
                  }}
                />
              </label>
              <label className="flex flex-col gap-1 text-label">
                IPAM field → file header mapping (JSON)
                <textarea
                  className="min-h-64 rounded-control border border-control-border bg-surface p-2 font-mono text-body"
                  spellCheck={false}
                  value={mappingText}
                  onChange={(event) => setMappingText(event.target.value)}
                />
              </label>
              <div className="flex items-center gap-2 xl:col-span-2">
                <Button
                  type="submit"
                  disabled={!importFile}
                  isLoading={importPreviewMutation.isPending}
                >
                  <FileUp aria-hidden="true" className="size-4" />
                  Preview import
                </Button>
                {importPreview && importPreview.rows.some((row) => row.valid) ? (
                  <Button
                    type="button"
                    isLoading={importCommitMutation.isPending}
                    onClick={() => {
                      const skipped = importPreview.rows.filter((row) => !row.valid).length
                      if (
                        window.confirm(
                          `Commit ${importPreview.rows.length - skipped} valid rows from ${importPreview.file_name}, skipping ${skipped} invalid rows?`,
                        )
                      )
                        importCommitMutation.mutate()
                    }}
                  >
                    Commit valid rows
                  </Button>
                ) : null}
              </div>
            </form>
          </Card>
          {importPreview ? (
            <Card>
              <h3 className="mb-3 text-subsection-title">
                Preview: {importPreview.file_name} · {importPreview.row_count} rows ·{' '}
                {importPreview.error_count} error(s)
              </h3>
              {importPreview.errors.map((item) => (
                <p key={item} className="text-body text-danger">
                  {item}
                </p>
              ))}
              <Table>
                <TableHead>
                  <TableRow>
                    <TableHeaderCell>Row</TableHeaderCell>
                    <TableHeaderCell>CIDR / name</TableHeaderCell>
                    <TableHeaderCell>Validation</TableHeaderCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {importPreview.rows.map((row) => (
                    <TableRow key={row.row_number}>
                      <TableCell>{row.row_number}</TableCell>
                      <TableCell className="font-mono">
                        {row.cidr ?? '—'}
                        <div className="font-sans text-label text-muted">{row.name ?? ''}</div>
                      </TableCell>
                      <TableCell>
                        {row.valid ? <Badge tone="up">Valid</Badge> : row.errors.join('; ')}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </Card>
          ) : null}
          <Card>
            <h3 className="mb-3 text-subsection-title">Import history and rollback</h3>
            <Table>
              <TableHead>
                <TableRow>
                  <TableHeaderCell>Batch / file</TableHeaderCell>
                  <TableHeaderCell>Rows</TableHeaderCell>
                  <TableHeaderCell>Status</TableHeaderCell>
                  <TableHeaderCell>Created</TableHeaderCell>
                  <TableHeaderCell>Action</TableHeaderCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {(importBatchesQuery.data ?? []).map((batch: IpamImportBatch) => (
                  <TableRow key={batch.id}>
                    <TableCell>
                      #{batch.id} · {batch.file_name}
                    </TableCell>
                    <TableCell>
                      {batch.row_count} · {batch.error_count} error(s)
                    </TableCell>
                    <TableCell>
                      <Badge tone={batch.status === 'committed' ? 'up' : 'neutral'}>
                        {batch.status}
                      </Badge>
                    </TableCell>
                    <TableCell>{new Date(batch.created_at).toLocaleString()}</TableCell>
                    <TableCell>
                      {batch.status === 'committed' ? (
                        <Button
                          variant="secondary"
                          isLoading={importUndoMutation.isPending}
                          onClick={() => {
                            if (
                              window.confirm(
                                `Undo import batch ${batch.id}? Imported prefixes will be retired; any blocks with later assignments or address records cannot be undone.`,
                              )
                            )
                              importUndoMutation.mutate(batch.id)
                          }}
                        >
                          Undo import
                        </Button>
                      ) : (
                        '—'
                      )}
                    </TableCell>
                  </TableRow>
                ))}
                {importBatchesQuery.data?.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={5}>No import batches found.</TableCell>
                  </TableRow>
                ) : null}
              </TableBody>
            </Table>
          </Card>
        </>
      ) : null}

      {tab === 'operations' ? (
        <>
          <Card>
            <h3 className="mb-3 text-subsection-title">Subnet, resize, merge, or summarize</h3>
            <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-4">
              <label className="flex flex-col gap-1 text-label">
                Operation
                <select
                  className={INPUT}
                  value={operationType}
                  onChange={(event) => {
                    setOperationType(event.target.value as typeof operationType)
                    setOperationPreview(null)
                  }}
                >
                  <option value="split">Split into subnets</option>
                  <option value="resize">Resize prefix</option>
                  <option value="merge">Merge adjacent prefixes</option>
                </select>
              </label>
              {operationType !== 'merge' ? (
                <label className="flex flex-col gap-1 text-label">
                  Prefix
                  <select
                    className={INPUT}
                    value={operationPrefixId}
                    onChange={(event) => setOperationPrefixId(event.target.value)}
                  >
                    <option value="">Select prefix</option>
                    {prefixes
                      .filter((prefix) => prefix.status !== 'quarantine')
                      .map((prefix) => (
                        <option key={prefix.id} value={prefix.id}>
                          {prefix.cidr} · {prefix.name}
                        </option>
                      ))}
                  </select>
                </label>
              ) : null}
              {operationType !== 'merge' ? (
                <Input
                  label="New prefix length"
                  type="number"
                  min={0}
                  max={128}
                  value={newPrefixLength}
                  onChange={(event) => setNewPrefixLength(event.target.value)}
                />
              ) : null}
              {operationType === 'split' ? (
                <Input
                  label="Subnet name"
                  value={splitName}
                  onChange={(event) => setSplitName(event.target.value)}
                  required
                />
              ) : null}
              {operationType === 'split' ? (
                <Input
                  label="Number of child prefixes"
                  type="number"
                  min={1}
                  max={1000}
                  value={splitCount}
                  onChange={(event) => setSplitCount(event.target.value)}
                />
              ) : null}
              {operationType === 'merge' ? (
                <Input
                  label="Prefix IDs (comma separated)"
                  value={mergePrefixIds}
                  onChange={(event) => setMergePrefixIds(event.target.value)}
                />
              ) : null}
              {operationType === 'merge' ? (
                <Input
                  label="Merged prefix name"
                  value={mergeName}
                  onChange={(event) => setMergeName(event.target.value)}
                />
              ) : null}
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              <Button
                disabled={
                  operationType !== 'merge'
                    ? !operationPrefixId ||
                      !newPrefixLength ||
                      (operationType === 'split' && !splitName.trim())
                    : !mergeName.trim()
                }
                onClick={() => void runOperation(true)}
              >
                Preview operation
              </Button>
              {operationPreview ? (
                <Button
                  onClick={() => {
                    if (
                      window.confirm(
                        `Execute ${operationPreview.operation} for ${operationPreview.cidrs.join(', ')}? Review the displayed warnings before continuing.`,
                      )
                    )
                      void runOperation(false)
                  }}
                >
                  Confirm operation
                </Button>
              ) : null}
            </div>
            {operationPreview ? (
              <div className="mt-3 rounded-control bg-background p-3">
                <strong>{operationPreview.operation}</strong>
                <p className="mt-1 break-words font-mono text-body">
                  {operationPreview.cidrs.join(', ') || 'No resulting CIDRs'}
                </p>
                {operationPreview.warnings.map((warning) => (
                  <p key={warning} className="mt-1 text-label text-danger">
                    {warning}
                  </p>
                ))}
              </div>
            ) : null}
          </Card>
          <Card>
            <h3 className="text-subsection-title">Route summarization</h3>
            <form
              className="mt-2 flex flex-wrap items-end gap-2"
              onSubmit={(event) => void runRouteSummary(event)}
            >
              <Input
                label="Prefix IDs (comma separated)"
                value={routeSummaryIds}
                onChange={(event) => setRouteSummaryIds(event.target.value)}
              />
              <Button type="submit">
                <Network aria-hidden="true" className="size-4" />
                Summarize routes
              </Button>
            </form>
            {routeSummary ? (
              <p className="mt-3 break-words font-mono text-body">
                {routeSummary.join(', ') || 'No routes returned.'}
              </p>
            ) : null}
          </Card>
        </>
      ) : null}

      {tab === 'reports' ? (
        <Card>
          <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
            <div>
              <h3 className="text-subsection-title">Allocation and utilization reports</h3>
              <p className="text-label text-muted">
                Root blocks show total, assigned, reserved, and free capacity, largest free prefix,
                child subnet counts, and assignment recipients.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              {(['blocks', 'customers', 'providers', 'return-obligations'] as const).map(
                (report) => (
                  <div key={report} className="flex gap-1">
                    <Button
                      variant="secondary"
                      onClick={() =>
                        void exportIpamReport(report)
                          .then((blob) => download(blob, `ipam-${report}.pdf`))
                          .catch((cause: Error) => setError(cause.message))
                      }
                    >
                      {report} PDF
                    </Button>
                  </div>
                ),
              )}
            </div>
          </div>
          <Table>
            <TableHead>
              <TableRow>
                <TableHeaderCell>Root block</TableHeaderCell>
                <TableHeaderCell>Provenance</TableHeaderCell>
                <TableHeaderCell>Total / used</TableHeaderCell>
                <TableHeaderCell>Reserved / free</TableHeaderCell>
                <TableHeaderCell>Largest free range</TableHeaderCell>
                <TableHeaderCell>Subnet counts</TableHeaderCell>
                <TableHeaderCell>Recipients</TableHeaderCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {(reportsQuery.data ?? []).map((report: IpamBlockReport) => (
                <TableRow key={report.prefix_id}>
                  <TableCell className="font-mono">
                    {report.cidr}
                    <div className="font-sans text-label text-muted">{report.name}</div>
                  </TableCell>
                  <TableCell>
                    {report.source_type?.toUpperCase() ?? '—'} · {report.provider ?? '—'}
                  </TableCell>
                  <TableCell>
                    {BigInt(report.total_addresses).toLocaleString()} /{' '}
                    {BigInt(report.used_addresses).toLocaleString()}
                  </TableCell>
                  <TableCell>
                    {BigInt(report.reserved_addresses).toLocaleString()} /{' '}
                    {BigInt(report.free_addresses).toLocaleString()}
                  </TableCell>
                  <TableCell className="font-mono">{report.largest_free_prefix ?? '—'}</TableCell>
                  <TableCell>
                    {Object.entries(report.child_counts_by_prefix)
                      .map(([length, count]) => `${length}: ${count}`)
                      .join(' · ') || 'None'}
                  </TableCell>
                  <TableCell>
                    {report.recipients.length
                      ? report.recipients
                          .map((assignment) => `${assignment.customer_name} (${assignment.status})`)
                          .join(', ')
                      : 'None'}
                  </TableCell>
                </TableRow>
              ))}
              {reportsQuery.data?.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={7}>
                    No active root blocks are available for reporting.
                  </TableCell>
                </TableRow>
              ) : null}
            </TableBody>
          </Table>
        </Card>
      ) : null}

      {tab === 'search' ? (
        <Card>
          <h3 className="text-subsection-title">Find a managed IP address</h3>
          <p className="mt-1 text-label text-muted">
            Search is exact-match and returns the containing managed prefix plus current and
            historical customer assignments.
          </p>
          <form
            className="mt-3 flex flex-wrap items-end gap-2"
            onSubmit={(event) => {
              event.preventDefault()
              searchMutation.mutate()
            }}
          >
            <Input
              label="IPv4 or IPv6 address"
              required
              value={searchText}
              onChange={(event) => setSearchText(event.target.value)}
              placeholder="192.0.2.14 or 2001:db8::14"
            />
            <Button type="submit" isLoading={searchMutation.isPending}>
              <Search aria-hidden="true" className="size-4" />
              Search IP
            </Button>
          </form>
          {searchResult ? (
            <div className="mt-4 grid gap-3 md:grid-cols-2">
              <div className="rounded-control bg-background p-3">
                <strong className="font-mono">{searchResult.address}</strong>
                <p className="mt-1 font-mono">{searchResult.prefix.cidr}</p>
                <p>
                  {searchResult.prefix.name} · VRF {searchResult.prefix.vrf}
                </p>
                <p className="text-label text-muted">Status: {searchResult.prefix.status}</p>
                <div className="mt-3 flex flex-wrap gap-2">
                  <Link
                    to={`/tools?tool=ip_lookup&target=${encodeURIComponent(searchResult.address)}`}
                    className="inline-flex h-9 items-center rounded-control border border-border px-2.5 text-label font-medium text-primary hover:bg-background"
                  >
                    IP lookup
                  </Link>
                  <Link
                    to={`/tools?tool=ping&target=${encodeURIComponent(searchResult.address)}`}
                    className="inline-flex h-9 items-center rounded-control border border-border px-2.5 text-label font-medium text-primary hover:bg-background"
                  >
                    Ping
                  </Link>
                </div>
                {searchResult.current_assignment ? (
                  <p className="mt-2">
                    Current recipient: {searchResult.current_assignment.customer_name}
                  </p>
                ) : (
                  <p className="mt-2">No active customer assignment.</p>
                )}
              </div>
              <div>
                <h4 className="mb-2 font-semibold">Assignment history</h4>
                {searchResult.assignment_history.map((assignment) => (
                  <p key={assignment.id} className="border-b border-border py-2">
                    {assignment.customer_name} · {assignment.start_date} –{' '}
                    {assignment.end_date ?? 'current'} · {assignment.status}
                  </p>
                ))}
              </div>
            </div>
          ) : null}
          <p className="mt-4 text-label text-muted">
            Registry references:{' '}
            <a
              className="text-primary underline"
              href={`https://wq.apnic.net/static/search.html?query=${encodeURIComponent(searchText.trim())}`}
              target="_blank"
              rel="noreferrer"
            >
              APNIC Whois
            </a>{' '}
            ·{' '}
            <a
              className="text-primary underline"
              href={`https://bgp.tools/prefix/${encodeURIComponent(searchText.trim())}`}
              target="_blank"
              rel="noreferrer"
            >
              BGP.tools
            </a>
          </p>
        </Card>
      ) : null}
    </div>
  )
}
