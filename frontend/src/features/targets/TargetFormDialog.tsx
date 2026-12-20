import { useState } from 'react'
import type { FormEvent } from 'react'

import { Button, Dialog, Input } from '@/components'
import { useHosts } from '@/features/hosts/useHosts'
import { ApiError } from '@/services/api'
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
  const [selectedConsoleHostId, setSelectedConsoleHostId] = useState<string>('')
  const [error, setError] = useState<string | null>(null)

  const consoleHosts = useHosts()
  const existingTargets = useTargets()
  const createTarget = useCreateTarget()
  const updateTarget = useUpdateTarget()
  const saving = createTarget.isPending || updateTarget.isPending

  const existingTargetHosts = new Set(
    (existingTargets.data ?? []).map((item) => item.host_or_ip.toLowerCase()),
  )

  function handleSelectConsoleHost(hostIdValue: string) {
    setSelectedConsoleHostId(hostIdValue)
    if (!hostIdValue) return
    const chosen = (consoleHosts.data ?? []).find((item) => String(item.id) === hostIdValue)
    if (!chosen) return
    setName(chosen.name)
    setHost(chosen.address)
    if (chosen.group_name && !site.trim()) {
      setSite(chosen.group_name)
    }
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

    const input: TargetInput = {
      name: name.trim(),
      host_or_ip: host.trim(),
      protocol,
      port: protocol === 'icmp' ? null : Number(port),
      interval_ms: Number(interval),
      timeout_ms: Number(timeout),
      payload_bytes: Number(payload),
      site: site.trim() || null,
      subnet: subnet.trim() || null,
      tags_json: parsedTags,
      df_flag: dfFlag,
      dscp: Number(dscp),
      dns_check_enabled: dnsCheck,
      auto_trace_profile: profile,
      alert_overrides_json: parsedOverrides,
      enabled,
    }

    try {
      if (target === null) {
        await createTarget.mutateAsync(input)
      } else {
        await updateTarget.mutateAsync({ id: target.id, input })
      }
      onClose()
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Could not save the target.')
    }
  }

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
          <Button type="submit" form="target-form" isLoading={saving} disabled={!name || !host}>
            {target === null ? 'Add target' : 'Save changes'}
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
          <label className="flex flex-col gap-1 text-label font-medium text-ink">
            Pick from Console device list (optional)
            <select
              className={SELECT}
              value={selectedConsoleHostId}
              onChange={(event) => handleSelectConsoleHost(event.target.value)}
            >
              <option value="">Enter manually or choose a Console device...</option>
              {(consoleHosts.data ?? []).map((item) => {
                const alreadyAdded = existingTargetHosts.has(item.address.toLowerCase())
                return (
                  <option key={item.id} value={String(item.id)}>
                    {item.name} ({item.address})
                    {item.group_name ? ` [${item.group_name}]` : ''}
                    {alreadyAdded ? ' — already in Targets' : ''}
                  </option>
                )
              })}
            </select>
          </label>
        ) : null}

        <Input label="Description" value={name} onChange={(event) => setName(event.target.value)} />
        <Input
          label="Host or IP"
          value={host}
          onChange={(event) => setHost(event.target.value)}
          autoComplete="off"
        />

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
