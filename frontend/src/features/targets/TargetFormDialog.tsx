import { useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { ChevronDown, Search } from 'lucide-react'

import { Button, Dialog, Input } from '@/components'
import { useHosts } from '@/features/hosts/useHosts'
import type { Host } from '@/types/host'
import type { Target, TargetInput, TargetProtocol } from '@/types/target'

import { useCreateTarget, useTargets, useUpdateTarget } from './useTargets'

interface TargetFormDialogProps {
  target: Target | null
  onClose: () => void
}

const SELECT =
  'h-9 w-full rounded-control border border-border bg-surface px-3 text-body text-ink focus:border-primary focus:outline-none'

export function TargetFormDialog({ target, onClose }: TargetFormDialogProps) {
  const [name, setName] = useState(target?.name ?? '')
  const [host, setHost] = useState(target?.host_or_ip ?? '')
  const [notes, setNotes] = useState(target?.notes ?? '')
  const [protocol, setProtocol] = useState<TargetProtocol>(target?.protocol ?? 'icmp')
  const [port, setPort] = useState(
    target?.port === null || target?.port === undefined ? '' : String(target.port),
  )
  const [interval, setInterval] = useState(String(target?.interval_ms ?? 5000))
  const [timeout, setTimeoutMs] = useState(String(target?.timeout_ms ?? 1000))
  const [payload, setPayload] = useState(String(target?.payload_bytes ?? 56))
  const [site, setSite] = useState(target?.site ?? '')
  const [subnet, setSubnet] = useState(target?.subnet ?? '')
  const [tags, setTags] = useState(JSON.stringify(target?.tags_json ?? {}))
  const [dfFlag, setDfFlag] = useState(target?.df_flag ?? false)
  const [dscp, setDscp] = useState(String(target?.dscp ?? 0))
  const [dnsCheck, setDnsCheck] = useState(target?.dns_check_enabled ?? false)
  const [profile, setProfile] = useState(target?.auto_trace_profile ?? 'default')
  const [overrides, setOverrides] = useState(
    JSON.stringify(target?.alert_overrides_json ?? {}, null, 2),
  )
  const [enabled, setEnabled] = useState(target?.enabled ?? true)
  const [selectedConsoleHostIds, setSelectedConsoleHostIds] = useState<readonly number[]>([])
  const [pickerOpen, setPickerOpen] = useState(false)
  const [pickerSearch, setPickerSearch] = useState('')
  const [submittingBatch, setSubmittingBatch] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const consoleHosts = useHosts()
  const existingTargets = useTargets()
  const createTarget = useCreateTarget()
  const updateTarget = useUpdateTarget()
  const saving = submittingBatch || createTarget.isPending || updateTarget.isPending

  const allConsoleHosts = useMemo(() => consoleHosts.data ?? [], [consoleHosts.data])
  const availableConsoleHosts = useMemo(
    () =>
      allConsoleHosts.filter((host) => {
        const linkedTarget = existingTargets.data?.find((item) => item.id === host.target_id)
        return linkedTarget === undefined || !linkedTarget.show_in_target_list
      }),
    [allConsoleHosts, existingTargets.data],
  )
  const selectedHosts: readonly Host[] = useMemo(
    () => allConsoleHosts.filter((item) => selectedConsoleHostIds.includes(item.id)),
    [allConsoleHosts, selectedConsoleHostIds],
  )
  const hasLinkedConsoleTargets = selectedHosts.some((host) =>
    existingTargets.data?.some((item) => item.id === host.target_id && !item.show_in_target_list),
  )
  const isMultiSelect = target === null && selectedHosts.length > 1

  const filteredConsoleHosts = useMemo(() => {
    const q = pickerSearch.trim().toLowerCase()
    if (!q) return availableConsoleHosts
    return availableConsoleHosts.filter((item) =>
      [item.name, item.address, item.group_name ?? ''].join(' ').toLowerCase().includes(q),
    )
  }, [availableConsoleHosts, pickerSearch])

  function applySelection(nextIds: readonly number[]) {
    setSelectedConsoleHostIds(nextIds)
    if (nextIds.length === 1) {
      const chosen = allConsoleHosts.find((item) => item.id === nextIds[0])
      if (chosen) {
        setName(chosen.name)
        setHost(chosen.address)
        if (chosen.group_name && !site.trim()) {
          setSite(chosen.group_name)
        }
      }
    } else if (selectedConsoleHostIds.length === 1) {
      const previous = allConsoleHosts.find((item) => item.id === selectedConsoleHostIds[0])
      if (nextIds.length === 0) {
        setName('')
        setHost('')
      }
      if (previous?.group_name && site === previous.group_name) {
        setSite('')
      }
    }
  }

  function toggleConsoleHost(hostId: number) {
    const exists = selectedConsoleHostIds.includes(hostId)
    const nextIds = exists
      ? selectedConsoleHostIds.filter((id) => id !== hostId)
      : [...selectedConsoleHostIds, hostId]
    applySelection(nextIds)
  }

  function selectAllAvailable() {
    const available = availableConsoleHosts.map((item) => item.id)
    applySelection(available)
  }

  function clearSelection() {
    applySelection([])
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)

    let parsedTags: Record<string, unknown>
    let parsedOverrides: Record<string, unknown>
    try {
      parsedTags = JSON.parse(tags || '{}') as Record<string, unknown>
      parsedOverrides = JSON.parse(overrides || '{}') as Record<string, unknown>
    } catch {
      setError('Tags and alert overrides must be valid JSON.')
      return
    }

    const baseFields = {
      protocol,
      port: protocol === 'icmp' ? null : Number(port),
      interval_ms: Number(interval),
      timeout_ms: Number(timeout),
      payload_bytes: Number(payload),
      subnet: subnet.trim() || null,
      tags_json: parsedTags,
      df_flag: dfFlag,
      dscp: Number(dscp),
      dns_check_enabled: dnsCheck,
      auto_trace_profile: profile,
      alert_overrides_json: parsedOverrides,
      enabled,
    }

    if (target === null && selectedHosts.length > 0) {
      setSubmittingBatch(true)
      let remainingIds = [...selectedConsoleHostIds]
      try {
        for (const chosen of selectedHosts) {
          const singleHostSelection = selectedHosts.length === 1
          const input: TargetInput = {
            ...baseFields,
            name: singleHostSelection ? name.trim() : chosen.name.trim(),
            host_or_ip: singleHostSelection ? host.trim() : chosen.address.trim(),
            site: site.trim() || chosen.group_name || null,
            notes: singleHostSelection ? notes.trim() || null : chosen.notes,
          }
          const linkedTarget = existingTargets.data?.find((item) => item.id === chosen.target_id)
          if (linkedTarget) {
            if (linkedTarget.show_in_target_list) {
              throw new Error(`${chosen.name} is already in Targets.`)
            }
            await updateTarget.mutateAsync({
              id: linkedTarget.id,
              input: { show_in_target_list: true },
            })
          } else {
            await createTarget.mutateAsync(input)
          }
          remainingIds = remainingIds.filter((id) => id !== chosen.id)
        }
        onClose()
      } catch (caught) {
        if (remainingIds.length < selectedConsoleHostIds.length) {
          setSelectedConsoleHostIds(remainingIds)
        }
        const failedHost = allConsoleHosts.find((item) => item.id === remainingIds[0])
        const reason = caught instanceof Error ? caught.message : 'Could not save the target.'
        setError(failedHost ? `Failed on "${failedHost.name}": ${reason}` : reason)
      } finally {
        setSubmittingBatch(false)
      }
      return
    }

    const input: TargetInput = {
      ...baseFields,
      name: name.trim(),
      host_or_ip: host.trim(),
      site: site.trim() || null,
      notes: notes.trim() || null,
    }

    try {
      if (target === null) {
        await createTarget.mutateAsync(input)
      } else {
        await updateTarget.mutateAsync({ id: target.id, input })
      }
      onClose()
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Could not save the target.')
    }
  }

  const canSubmit =
    (target === null && selectedHosts.length > 0) || (name.trim() !== '' && host.trim() !== '')
  const waitingForTargetLinks =
    target === null &&
    selectedHosts.length > 0 &&
    (existingTargets.isPending || existingTargets.isError)
  const submitLabel =
    target !== null
      ? 'Save changes'
      : isMultiSelect
        ? `Add ${String(selectedHosts.length)} targets`
        : 'Add target'

  const pickerSummary =
    selectedHosts.length === 0
      ? 'Enter manually or choose Console devices...'
      : selectedHosts.length === 1
        ? `${selectedHosts[0]?.name ?? ''} (${selectedHosts[0]?.address ?? ''})`
        : `${String(selectedHosts.length)} Console devices selected`

  return (
    <Dialog
      open
      title={target === null ? 'Add target' : 'Edit target'}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button
            type="submit"
            form="target-form"
            isLoading={saving}
            disabled={!canSubmit || waitingForTargetLinks}
          >
            {submitLabel}
          </Button>
        </>
      }
    >
      <form id="target-form" className="flex flex-col gap-3" onSubmit={handleSubmit} noValidate>
        {error ? (
          <p role="alert" className="text-label text-status-down">
            {error}
          </p>
        ) : null}

        {target === null ? (
          <div className="flex flex-col gap-1.5">
            <span className="text-label font-medium text-ink">
              Pick from Console device list (optional)
            </span>
            <button
              type="button"
              aria-label="Pick from Console device list (optional)"
              aria-expanded={pickerOpen}
              onClick={() => setPickerOpen((prev) => !prev)}
              className="flex h-9 w-full items-center justify-between gap-2 rounded-control border border-border bg-surface px-3 text-left text-body text-ink hover:border-primary focus:border-primary focus:outline-none"
            >
              <span className="truncate">{pickerSummary}</span>
              <ChevronDown
                aria-hidden="true"
                className={`size-4 shrink-0 text-muted transition-transform ${
                  pickerOpen ? 'rotate-180' : ''
                }`}
              />
            </button>
            {hasLinkedConsoleTargets ? (
              <p className="text-label text-muted">
                Existing Console monitoring settings will be preserved when you add this device.
              </p>
            ) : null}

            {pickerOpen ? (
              <div className="flex flex-col gap-2 rounded-control border border-border bg-background/60 p-2.5">
                {existingTargets.isPending ? (
                  <p className="text-label text-muted">Loading existing target links...</p>
                ) : null}
                {existingTargets.isError ? (
                  <p role="alert" className="text-label text-status-down">
                    Existing targets could not be loaded. Retry before adding a Console device.
                  </p>
                ) : null}
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label className="relative flex flex-1 items-center">
                    <Search
                      aria-hidden="true"
                      className="pointer-events-none absolute left-2.5 size-3.5 text-muted"
                    />
                    <input
                      type="search"
                      aria-label="Filter Console devices"
                      placeholder="Filter Console devices..."
                      value={pickerSearch}
                      onChange={(event) => setPickerSearch(event.target.value)}
                      className="h-8 w-full rounded-control border border-border bg-surface pl-8 pr-2.5 text-label text-ink"
                    />
                  </label>
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={selectAllAvailable}
                      className="rounded px-2 py-1 text-label font-medium text-primary hover:bg-surface"
                    >
                      Select all
                    </button>
                    {selectedConsoleHostIds.length > 0 ? (
                      <button
                        type="button"
                        onClick={clearSelection}
                        className="rounded px-2 py-1 text-label text-muted hover:bg-surface hover:text-ink"
                      >
                        Clear
                      </button>
                    ) : null}
                  </div>
                </div>

                {filteredConsoleHosts.length === 0 ? (
                  <p className="py-2 text-center text-label text-muted">
                    {allConsoleHosts.length === 0
                      ? 'No devices in Console yet.'
                      : availableConsoleHosts.length === 0
                        ? 'All Console devices are already in Targets.'
                        : 'No Console devices match your filter.'}
                  </p>
                ) : (
                  <div className="flex max-h-44 flex-col gap-1 overflow-y-auto pr-1">
                    {filteredConsoleHosts.map((item) => {
                      const checked = selectedConsoleHostIds.includes(item.id)
                      return (
                        <label
                          key={item.id}
                          className={`flex cursor-pointer items-center justify-between gap-2 rounded-control px-2 py-1.5 text-label transition-colors ${
                            checked ? 'bg-surface font-medium text-ink' : 'hover:bg-surface/70'
                          }`}
                        >
                          <span className="flex min-w-0 items-center gap-2">
                            <input
                              type="checkbox"
                              checked={checked}
                              onChange={() => toggleConsoleHost(item.id)}
                            />
                            <span className="truncate">{item.name}</span>
                            <span className="font-mono text-muted">({item.address})</span>
                            {item.group_name ? (
                              <span className="rounded bg-surface px-1.5 py-0.5 text-[11px] text-muted">
                                {item.group_name}
                              </span>
                            ) : null}
                          </span>
                        </label>
                      )
                    })}
                  </div>
                )}
              </div>
            ) : null}
          </div>
        ) : null}

        {isMultiSelect ? (
          <p className="rounded-control border border-border bg-background/50 px-3 py-2 text-label text-muted">
            Adding {String(selectedHosts.length)} Console devices using their own names and
            addresses with the shared protocol, timing, and alert settings below.
          </p>
        ) : (
          <>
            <Input
              label="Description"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
            <Input
              label="Host or IP"
              value={host}
              onChange={(event) => setHost(event.target.value)}
              autoComplete="off"
            />
            <Input label="Notes" value={notes} onChange={(event) => setNotes(event.target.value)} />
          </>
        )}

        <div className="grid grid-cols-2 gap-3">
          <label className="flex flex-col gap-1 text-label font-medium text-ink">
            Protocol
            <select
              className={SELECT}
              value={protocol}
              onChange={(event) => setProtocol(event.target.value as TargetProtocol)}
            >
              <option value="icmp">ICMP</option>
              <option value="tcp">TCP connect</option>
              <option value="udp">UDP</option>
            </select>
          </label>
          <Input
            label="Port"
            inputMode="numeric"
            value={port}
            disabled={protocol === 'icmp'}
            onChange={(event) => setPort(event.target.value)}
          />
        </div>

        <div className="grid grid-cols-3 gap-3">
          <Input
            label="Interval (ms)"
            inputMode="numeric"
            value={interval}
            onChange={(event) => setInterval(event.target.value)}
          />
          <Input
            label="Timeout (ms)"
            inputMode="numeric"
            value={timeout}
            onChange={(event) => setTimeoutMs(event.target.value)}
          />
          <Input
            label="Payload (bytes)"
            inputMode="numeric"
            value={payload}
            onChange={(event) => setPayload(event.target.value)}
          />
        </div>

        <div className="grid grid-cols-2 gap-3">
          <Input label="Site" value={site} onChange={(event) => setSite(event.target.value)} />
          <Input
            label="Subnet"
            value={subnet}
            onChange={(event) => setSubnet(event.target.value)}
          />
        </div>

        <Input
          label="Tags (JSON)"
          value={tags}
          onChange={(event) => setTags(event.target.value)}
          autoComplete="off"
        />

        <div className="grid grid-cols-2 gap-3">
          <label className="flex flex-col gap-1 text-label font-medium text-ink">
            Alert profile
            <select
              className={SELECT}
              value={profile}
              onChange={(event) => setProfile(event.target.value as 'default' | 'clean' | 'noisy')}
            >
              <option value="default">Default</option>
              <option value="clean">Clean / low jitter</option>
              <option value="noisy">Noisy WAN / wireless</option>
            </select>
          </label>
          <Input
            label="DSCP (0-63)"
            inputMode="numeric"
            value={dscp}
            onChange={(event) => setDscp(event.target.value)}
          />
        </div>

        <label className="flex flex-col gap-1 text-label font-medium text-ink">
          Alert overrides (JSON, optional)
          <textarea
            className={`${SELECT} min-h-24 py-2 font-mono`}
            value={overrides}
            onChange={(event) => setOverrides(event.target.value)}
            spellCheck={false}
          />
        </label>

        <label className="flex items-center gap-2 text-body">
          <input
            type="checkbox"
            checked={dnsCheck}
            onChange={(event) => setDnsCheck(event.target.checked)}
          />
          DNS timing
        </label>

        <label className="flex items-center gap-2 text-body">
          <input
            type="checkbox"
            checked={dfFlag}
            onChange={(event) => setDfFlag(event.target.checked)}
          />
          Set DF flag (ICMP)
        </label>

        <label className="flex items-center gap-2 text-body">
          <input
            type="checkbox"
            checked={enabled}
            onChange={(event) => setEnabled(event.target.checked)}
          />
          Enabled
        </label>
      </form>
    </Dialog>
  )
}
