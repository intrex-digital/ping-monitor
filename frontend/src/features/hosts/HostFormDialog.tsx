import { useState } from 'react'
import type { FormEvent } from 'react'
import { Plus, Trash2 } from 'lucide-react'

import { Button, Dialog, Input } from '@/components'
import { ApiError } from '@/services/api'
import type { Host } from '@/types/host'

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
}

function emptyDraft(id: number): HostDraft {
  return { id, name: '', address: '', groupName: '', notes: '' }
}

/**
 * The add and edit form.
 *
 * It is mounted fresh for each host (the caller keys it), so the fields start from the host being
 * edited without an effect copying props into state. When adding, an "Add more" button lets the
 * operator queue multiple device entries in one submission.
 */
export function HostFormDialog({ host, onClose }: HostFormDialogProps) {
  const [nextId, setNextId] = useState(2)
  const [entries, setEntries] = useState<readonly HostDraft[]>(() => [
    {
      id: 1,
      name: host?.name ?? '',
      address: host?.address ?? '',
      groupName: host?.group_name ?? '',
      notes: host?.notes ?? '',
    },
  ])
  const [error, setError] = useState<string | null>(null)
  const [submittingBatch, setSubmittingBatch] = useState(false)

  const createHost = useCreateHost()
  const updateHost = useUpdateHost()
  const isSaving = submittingBatch || createHost.isPending || updateHost.isPending

  const isAdding = host === null
  const allValid = entries.every(
    (entry) => entry.name.trim() !== '' && entry.address.trim() !== '',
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
      const input = {
        name: only.name.trim(),
        address: only.address.trim(),
        group_name: only.groupName.trim() || null,
        notes: only.notes.trim() || null,
      }
      try {
        await updateHost.mutateAsync({ id: host.id, input })
        onClose()
      } catch (caught) {
        setError(caught instanceof ApiError ? caught.message : 'Could not save the host.')
      }
      return
    }

    setSubmittingBatch(true)
    let remaining = [...entries]
    try {
      for (const entry of entries) {
        const input = {
          name: entry.name.trim(),
          address: entry.address.trim(),
          group_name: entry.groupName.trim() || null,
          notes: entry.notes.trim() || null,
        }
        await createHost.mutateAsync(input)
        remaining = remaining.slice(1)
      }
      onClose()
    } catch (caught) {
      if (remaining.length < entries.length) {
        setEntries(remaining)
      }
      const failedLabel = remaining[0]?.name.trim() || remaining[0]?.address.trim() || 'host'
      const reason = caught instanceof ApiError ? caught.message : 'Could not save the host.'
      setError(
        entries.length > 1
          ? `Failed on "${failedLabel}": ${reason}`
          : reason,
      )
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
          </div>
        ))}
      </form>
    </Dialog>
  )
}
