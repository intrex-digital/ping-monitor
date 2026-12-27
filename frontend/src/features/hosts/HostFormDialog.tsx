import { useState } from 'react'
import type { FormEvent } from 'react'
import { Plus, Trash2 } from 'lucide-react'

import { Button, Dialog, Input } from '@/components'
import { ApiError } from '@/services/api'
import type { Host } from '@/types/host'
import type { TargetProtocol } from '@/types/target'

import { useCreateHost, useUpdateHost } from './useHosts'

interface HostFormDialogProps {
  /** The host being edited, or null when adding one or more hosts. */
  host: Host | null
  onClose: () => void
}

interface HostDraft {
  readonly id: number
  readonly name: string
  readonly address: string
  readonly groupName: string
  readonly notes: string
  readonly protocol: TargetProtocol
  readonly port: string
  readonly intervalMs: string
  readonly timeoutMs: string
  readonly payloadBytes: string
  readonly dfFlag: boolean
  readonly dscp: string
  readonly dnsCheck: boolean
  readonly subnet: string
  readonly tagsJson: string
  readonly autoTraceProfile: 'default' | 'clean' | 'noisy'
  readonly alertOverridesJson: string
}

function emptyDraft(id: number): HostDraft {
  return {
    id,
    name: '',
    address: '',
    groupName: '',
    notes: '',
    protocol: 'icmp',
    port: '',
    intervalMs: '5000',
    timeoutMs: '1000',
    payloadBytes: '56',
    dfFlag: false,
    dscp: '0',
    dnsCheck: false,
    subnet: '',
    tagsJson: '{}',
    autoTraceProfile: 'default',
    alertOverridesJson: '{}',
  }
}

function draftFromHost(id: number, host: Host | null): HostDraft {
  return {
    ...emptyDraft(id),
    name: host?.name ?? '',
    address: host?.address ?? '',
    groupName: host?.group_name ?? '',
    notes: host?.notes ?? '',
    protocol: host?.protocol ?? 'icmp',
    port: host?.port == null ? '' : String(host.port),
    intervalMs: String(host?.interval_ms ?? 5000),
    timeoutMs: String(host?.timeout_ms ?? 1000),
    payloadBytes: String(host?.payload_bytes ?? 56),
    dfFlag: host?.df_flag ?? false,
    dscp: String(host?.dscp ?? 0),
    dnsCheck: host?.dns_check_enabled ?? false,
    subnet: host?.subnet ?? '',
    tagsJson: JSON.stringify(host?.tags_json ?? {}),
    autoTraceProfile: host?.auto_trace_profile ?? 'default',
    alertOverridesJson: JSON.stringify(host?.alert_overrides_json ?? {}, null, 2),
  }
}

function parseJsonObject(value: string, label: string): Record<string, unknown> {
  const parsed: unknown = JSON.parse(value || '{}')
  if (typeof parsed !== 'object' || parsed === null || Array.isArray(parsed)) {
    throw new Error(`${label} must be a JSON object.`)
  }
  return parsed as Record<string, unknown>
}

const SELECT =
  'h-9 w-full rounded-control border border-border bg-surface px-3 text-body text-ink focus:border-primary focus:outline-none'

/**
 * The add and edit form.
 *
 * It is mounted fresh for each host (the caller keys it), so the fields start from the host being
 * edited without an effect copying props into state. When adding, an "Add more" button lets the
 * operator queue multiple device entries in one submission.
 */
export function HostFormDialog({ host, onClose }: HostFormDialogProps) {
  const [nextId, setNextId] = useState(2)
  const [entries, setEntries] = useState<readonly HostDraft[]>(() => [draftFromHost(1, host)])
  const [error, setError] = useState<string | null>(null)
  const [submittingBatch, setSubmittingBatch] = useState(false)

  const createHost = useCreateHost()
  const updateHost = useUpdateHost()
  const isSaving = submittingBatch || createHost.isPending || updateHost.isPending

  const isAdding = host === null
  const allValid = entries.every(
    (entry) =>
      entry.name.trim() !== '' &&
      entry.address.trim() !== '' &&
      (entry.protocol === 'icmp' || entry.port.trim() !== ''),
  )

  function updateEntry(id: number, patch: Partial<Omit<HostDraft, 'id'>>) {
    setEntries((prev) => prev.map((entry) => (entry.id === id ? { ...entry, ...patch } : entry)))
  }

  function addMore() {
    const id = nextId
    setNextId((prev) => prev + 1)
    setEntries((prev) => [...prev, emptyDraft(id)])
    setError(null)
  }

  function removeEntry(id: number) {
    setEntries((prev) => (prev.length <= 1 ? prev : prev.filter((entry) => entry.id !== id)))
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)

    if (!isAdding) {
      const only = entries[0]
      if (!only) return
      try {
        await updateHost.mutateAsync({ id: host.id, input: toHostInput(only) })
        onClose()
      } catch (caught) {
        setError(
          caught instanceof ApiError || caught instanceof Error
            ? caught.message
            : 'Could not save the host.',
        )
      }
      return
    }

    setSubmittingBatch(true)
    let remaining = [...entries]
    try {
      for (const entry of entries) {
        await createHost.mutateAsync(toHostInput(entry))
        remaining = remaining.slice(1)
      }
      onClose()
    } catch (caught) {
      if (remaining.length < entries.length) {
        setEntries(remaining)
      }
      const failedLabel = remaining[0]?.name.trim() || remaining[0]?.address.trim() || 'host'
      const reason =
        caught instanceof ApiError || caught instanceof Error
          ? caught.message
          : 'Could not save the host.'
      setError(entries.length > 1 ? `Failed on "${failedLabel}": ${reason}` : reason)
    } finally {
      setSubmittingBatch(false)
    }
  }

  const submitLabel = !isAdding
    ? 'Save changes'
    : entries.length > 1
      ? `Add ${String(entries.length)} hosts`
      : 'Add host'

  return (
    <Dialog
      open
      title={isAdding ? 'Add host' : 'Edit host'}
      size={entries.length > 1 ? 'lg' : 'md'}
      onClose={onClose}
      footer={
        <>
          {isAdding ? (
            <Button
              type="button"
              variant="secondary"
              onClick={addMore}
              disabled={isSaving}
              className="mr-auto"
            >
              <Plus aria-hidden="true" className="size-4" />
              Add more
            </Button>
          ) : null}
          <Button variant="secondary" onClick={onClose} disabled={isSaving}>
            Cancel
          </Button>
          <Button type="submit" form="host-form" isLoading={isSaving} disabled={!allValid}>
            {submitLabel}
          </Button>
        </>
      }
    >
      <form id="host-form" className="flex flex-col gap-3" onSubmit={handleSubmit} noValidate>
        {error ? (
          <p role="alert" className="text-label text-status-down">
            {error}
          </p>
        ) : null}

        {entries.map((entry, index) => (
          <div
            key={entry.id}
            className={
              entries.length > 1
                ? 'flex flex-col gap-3 rounded-control border border-border bg-background/40 p-3'
                : 'flex flex-col gap-3'
            }
          >
            {entries.length > 1 ? (
              <div className="flex items-center justify-between border-b border-border pb-1.5">
                <span className="text-label font-semibold text-ink">
                  Device #{String(index + 1)}
                </span>
                <button
                  type="button"
                  onClick={() => removeEntry(entry.id)}
                  disabled={isSaving}
                  aria-label={`Remove device ${String(index + 1)}`}
                  className="inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-label text-muted hover:bg-background hover:text-status-down"
                >
                  <Trash2 aria-hidden="true" className="size-3.5" />
                  Remove
                </button>
              </div>
            ) : null}

            <Input
              label="Description"
              value={entry.name}
              autoFocus={index === 0}
              onChange={(event) => updateEntry(entry.id, { name: event.target.value })}
              disabled={isSaving}
            />
            <Input
              label="Host"
              value={entry.address}
              hint="An IPv4 address or a hostname"
              onChange={(event) => updateEntry(entry.id, { address: event.target.value })}
              disabled={isSaving}
            />
            <Input
              label="Group"
              value={entry.groupName}
              onChange={(event) => updateEntry(entry.id, { groupName: event.target.value })}
              disabled={isSaving}
            />
            <Input
              label="Notes"
              value={entry.notes}
              onChange={(event) => updateEntry(entry.id, { notes: event.target.value })}
              disabled={isSaving}
            />
            <div className="grid grid-cols-2 gap-3">
              <label className="flex flex-col gap-1 text-label font-medium text-ink">
                Protocol
                <select
                  className={SELECT}
                  value={entry.protocol}
                  disabled={isSaving}
                  onChange={(event) =>
                    updateEntry(entry.id, {
                      protocol: event.target.value as TargetProtocol,
                      port: event.target.value === 'icmp' ? '' : entry.port || '443',
                    })
                  }
                >
                  <option value="icmp">ICMP</option>
                  <option value="tcp">TCP connect</option>
                  <option value="udp">UDP</option>
                </select>
              </label>
              <Input
                label="Port"
                inputMode="numeric"
                value={entry.port}
                disabled={isSaving || entry.protocol === 'icmp'}
                onChange={(event) => updateEntry(entry.id, { port: event.target.value })}
              />
            </div>
            <div className="grid grid-cols-3 gap-3">
              <Input
                label="Interval (ms)"
                inputMode="numeric"
                value={entry.intervalMs}
                disabled={isSaving}
                onChange={(event) => updateEntry(entry.id, { intervalMs: event.target.value })}
              />
              <Input
                label="Timeout (ms)"
                inputMode="numeric"
                value={entry.timeoutMs}
                disabled={isSaving}
                onChange={(event) => updateEntry(entry.id, { timeoutMs: event.target.value })}
              />
              <Input
                label="Payload (bytes)"
                inputMode="numeric"
                value={entry.payloadBytes}
                disabled={isSaving}
                onChange={(event) => updateEntry(entry.id, { payloadBytes: event.target.value })}
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <Input
                label="Subnet"
                value={entry.subnet}
                disabled={isSaving}
                onChange={(event) => updateEntry(entry.id, { subnet: event.target.value })}
              />
              <Input
                label="DSCP (0-63)"
                inputMode="numeric"
                value={entry.dscp}
                disabled={isSaving}
                onChange={(event) => updateEntry(entry.id, { dscp: event.target.value })}
              />
            </div>
            <Input
              label="Tags (JSON)"
              value={entry.tagsJson}
              disabled={isSaving}
              onChange={(event) => updateEntry(entry.id, { tagsJson: event.target.value })}
            />
            <div className="grid grid-cols-2 gap-3">
              <label className="flex flex-col gap-1 text-label font-medium text-ink">
                Alert profile
                <select
                  className={SELECT}
                  value={entry.autoTraceProfile}
                  disabled={isSaving}
                  onChange={(event) =>
                    updateEntry(entry.id, {
                      autoTraceProfile: event.target.value as HostDraft['autoTraceProfile'],
                    })
                  }
                >
                  <option value="default">Default</option>
                  <option value="clean">Clean / low jitter</option>
                  <option value="noisy">Noisy WAN / wireless</option>
                </select>
              </label>
              <label className="flex flex-col gap-1 text-label font-medium text-ink">
                Alert overrides (JSON)
                <textarea
                  className={`${SELECT} min-h-9 py-2 font-mono`}
                  value={entry.alertOverridesJson}
                  disabled={isSaving}
                  onChange={(event) =>
                    updateEntry(entry.id, { alertOverridesJson: event.target.value })
                  }
                  spellCheck={false}
                />
              </label>
            </div>
            <div className="flex flex-wrap gap-4 text-body">
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={entry.dfFlag}
                  disabled={isSaving}
                  onChange={(event) => updateEntry(entry.id, { dfFlag: event.target.checked })}
                />
                Set DF flag
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={entry.dnsCheck}
                  disabled={isSaving}
                  onChange={(event) => updateEntry(entry.id, { dnsCheck: event.target.checked })}
                />
                DNS timing
              </label>
            </div>
          </div>
        ))}
      </form>
    </Dialog>
  )
}

function toHostInput(entry: HostDraft) {
  return {
    name: entry.name.trim(),
    address: entry.address.trim(),
    group_name: entry.groupName.trim() || null,
    notes: entry.notes.trim() || null,
    protocol: entry.protocol,
    port: entry.protocol === 'icmp' ? null : Number(entry.port),
    interval_ms: Number(entry.intervalMs),
    timeout_ms: Number(entry.timeoutMs),
    payload_bytes: Number(entry.payloadBytes),
    df_flag: entry.dfFlag,
    dscp: Number(entry.dscp),
    dns_check_enabled: entry.dnsCheck,
    subnet: entry.subnet.trim() || null,
    tags_json: parseJsonObject(entry.tagsJson, 'Tags'),
    auto_trace_profile: entry.autoTraceProfile,
    alert_overrides_json: parseJsonObject(entry.alertOverridesJson, 'Alert overrides'),
  }
}
