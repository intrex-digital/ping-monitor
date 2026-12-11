import { useState } from 'react'
import type { FormEvent } from 'react'

import { Button, Dialog, Input } from '@/components'
import { ApiError } from '@/services/api'
import type { Host } from '@/types/host'

import { useCreateHost, useUpdateHost } from './useHosts'

interface HostFormDialogProps {
  /** The host being edited, or null when adding one. */
  host: Host | null
  onClose: () => void
}

/**
 * The add and edit form.
 *
 * It is mounted fresh for each host (the caller keys it), so the fields start from the host being
 * edited without an effect copying props into state.
 */
export function HostFormDialog({ host, onClose }: HostFormDialogProps) {
  const [name, setName] = useState(host?.name ?? '')
  const [address, setAddress] = useState(host?.address ?? '')
  const [groupName, setGroupName] = useState(host?.group_name ?? '')
  const [notes, setNotes] = useState(host?.notes ?? '')
  const [error, setError] = useState<string | null>(null)

  const createHost = useCreateHost()
  const updateHost = useUpdateHost()
  const isSaving = createHost.isPending || updateHost.isPending

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)

    const input = {
      name: name.trim(),
      address: address.trim(),
      group_name: groupName.trim() || null,
      notes: notes.trim() || null,
    }

    try {
      if (host === null) {
        await createHost.mutateAsync(input)
      } else {
        await updateHost.mutateAsync({ id: host.id, input })
      }
      onClose()
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Could not save the host.')
    }
  }

  return (
    <Dialog
      open
      title={host === null ? 'Add host' : 'Edit host'}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={isSaving}>
            Cancel
          </Button>
          <Button type="submit" form="host-form" isLoading={isSaving} disabled={!name || !address}>
            {host === null ? 'Add host' : 'Save changes'}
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
        <Input
          label="Description"
          value={name}
          autoFocus
          onChange={(event) => setName(event.target.value)}
          disabled={isSaving}
        />
        <Input
          label="Host"
          value={address}
          hint="An IPv4 address or a hostname"
          onChange={(event) => setAddress(event.target.value)}
          disabled={isSaving}
        />
        <Input
          label="Group"
          value={groupName}
          onChange={(event) => setGroupName(event.target.value)}
          disabled={isSaving}
        />
        <Input
          label="Notes"
          value={notes}
          onChange={(event) => setNotes(event.target.value)}
          disabled={isSaving}
        />
      </form>
    </Dialog>
  )
}
