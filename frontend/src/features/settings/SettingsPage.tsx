import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'

import { Button, Card, Input } from '@/components'
import { ApiError } from '@/services/api'
import { logout } from '@/services/auth'
import type { Settings } from '@/types/monitoring'

import { useChangePassword, useSaveSettings, useSettings } from './useSettings'

type NumericSettingKey =
  | 'interval_seconds'
  | 'retry_seconds'
  | 'timeout_ms'
  | 'failure_threshold'
  | 'warning_latency_ms'
  | 'warning_loss_percent'

const FIELDS: { key: NumericSettingKey; label: string; hint: string; step: string }[] = [
  {
    key: 'interval_seconds',
    label: 'Interval (seconds)',
    hint: 'How often each host is pinged',
    step: '1',
  },
  {
    key: 'retry_seconds',
    label: 'Retry (seconds)',
    hint: 'How often a suspect host is retried',
    step: '0.5',
  },
  {
    key: 'timeout_ms',
    label: 'Timeout (milliseconds)',
    hint: 'How long to wait for a reply',
    step: '50',
  },
  {
    key: 'failure_threshold',
    label: 'Failures before Down',
    hint: 'Consecutive failures that mark a host down',
    step: '1',
  },
  {
    key: 'warning_latency_ms',
    label: 'Warning above (ms)',
    hint: 'Latency that shows a warning',
    step: '10',
  },
  {
    key: 'warning_loss_percent',
    label: 'Warning above (%)',
    hint: 'Loss that shows a warning',
    step: '0.5',
  },
]

export function SettingsPage() {
  const settings = useSettings()
  const save = useSaveSettings()
  const changePassword = useChangePassword()
  const queryClient = useQueryClient()
  const navigate = useNavigate()

  // The draft is derived rather than copied by an effect: until the form is touched it is whatever
  // the server returned, and the first keystroke starts a local copy.
  const [draft, setDraft] = useState<Settings | null>(null)
  const effective = draft ?? settings.data ?? null
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState<string | null>(null)

  // DESIGN.md: a success message disappears after four seconds.
  useEffect(() => {
    if (!saved) {
      return
    }
    const timer = setTimeout(() => setSaved(false), 4000)
    return () => clearTimeout(timer)
  }, [saved])

  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [passwordMessage, setPasswordMessage] = useState<string | null>(null)
  const [passwordError, setPasswordError] = useState<string | null>(null)

  async function handleSave(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (effective === null) {
      return
    }

    setError(null)
    setSaved(false)

    try {
      await save.mutateAsync({
        ...effective,
        external_lookups: Boolean(effective.external_lookups),
        rdap_lookups: Boolean(effective.rdap_lookups),
        port_scan_remote: Boolean(effective.port_scan_remote),
        sntp_server: effective.sntp_server ?? '',
        dns_resolver: effective.dns_resolver ?? '',
      })
      setSaved(true)
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Could not save the settings.')
    }
  }

  async function handlePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setPasswordError(null)
    setPasswordMessage(null)

    try {
      await changePassword.mutateAsync({ currentPassword, newPassword })
      // Changing the password signs every session out, including this one.
      setPasswordMessage('Password changed. Signing out...')
      await logout()
      queryClient.clear()
      navigate('/login', { replace: true })
    } catch (caught) {
      setPasswordError(
        caught instanceof ApiError ? caught.message : 'Could not change the password.',
      )
    }
  }

  return (
    <div className="grid w-full gap-4 lg:grid-cols-2 lg:items-start">
      <Card>
        <form className="flex flex-col gap-3" onSubmit={handleSave}>
          <p className="text-section-title">Monitoring</p>

          {effective === null ? (
            <p className="text-body text-muted">Loading...</p>
          ) : (
            <>
              {FIELDS.map((field) => (
                <Input
                  key={field.key}
                  label={field.label}
                  hint={field.hint}
                  type="number"
                  step={field.step}
                  value={String(effective[field.key])}
                  onChange={(event) =>
                    setDraft({ ...effective, [field.key]: Number(event.target.value) })
                  }
                />
              ))}

              <div className="mt-2 border-t border-border pt-3">
                <p className="text-section-title">Network lookup tools</p>
                <p className="mt-1 text-label text-muted">
                  External lookups are off by default for air-gapped installs. Enabling them sends
                  the queried target and this host&apos;s IP to third-party registries.
                </p>

                <div className="mt-3 flex flex-col gap-2.5">
                  <label className="flex items-start gap-2 text-body text-ink">
                    <input
                      type="checkbox"
                      className="mt-1 h-4 w-4 accent-primary"
                      checked={Boolean(effective.external_lookups)}
                      onChange={(event) =>
                        setDraft({ ...effective, external_lookups: event.target.checked })
                      }
                    />
                    <span>
                      <span className="font-medium">Enable external lookups</span>
                      <span className="block text-label text-muted">
                        Master switch for outbound MX, SNTP, RouteViews BGP and remote lookups.
                      </span>
                    </span>
                  </label>

                  <label className="flex items-start gap-2 text-body text-ink">
                    <input
                      type="checkbox"
                      className="mt-1 h-4 w-4 accent-primary"
                      checked={Boolean(effective.rdap_lookups)}
                      onChange={(event) =>
                        setDraft({ ...effective, rdap_lookups: event.target.checked })
                      }
                    />
                    <span>
                      <span className="font-medium">Enable RDAP &amp; Domain Whois</span>
                      <span className="block text-label text-muted">
                        Allows registration lookups for IP Lookup, Domain Whois and BGP ASN
                        Info/Whois.
                      </span>
                    </span>
                  </label>

                  <label className="flex items-start gap-2 text-body text-ink">
                    <input
                      type="checkbox"
                      className="mt-1 h-4 w-4 accent-primary"
                      checked={Boolean(effective.port_scan_remote)}
                      onChange={(event) =>
                        setDraft({ ...effective, port_scan_remote: event.target.checked })
                      }
                    />
                    <span>
                      <span className="font-medium">Allow remote port scans</span>
                      <span className="block text-label text-muted">
                        Authorised hosts only. Permits Port Scanner to target public IP addresses.
                      </span>
                    </span>
                  </label>

                  <Input
                    label="SNTP time server"
                    hint="Hostname or IP of the NTP server for SNTP checks (for example pool.ntp.org or an internal DC)"
                    placeholder="pool.ntp.org"
                    value={effective.sntp_server ?? ''}
                    onChange={(event) =>
                      setDraft({ ...effective, sntp_server: event.target.value })
                    }
                  />

                  <Input
                    label="MX DNS resolver"
                    hint="Optional DNS server IP/hostname for MX lookups; leave blank to use the system resolver"
                    placeholder="System resolver"
                    value={effective.dns_resolver ?? ''}
                    onChange={(event) =>
                      setDraft({ ...effective, dns_resolver: event.target.value })
                    }
                  />
                </div>
              </div>
            </>
          )}

          <div className="flex items-center gap-3">
            <Button type="submit" isLoading={save.isPending} disabled={effective === null}>
              Save settings
            </Button>
            {saved ? <span className="text-label text-status-up">Saved and applied.</span> : null}
            {error ? <span className="text-label text-status-down">{error}</span> : null}
          </div>
        </form>
      </Card>

      <Card>
        <form className="flex flex-col gap-3" onSubmit={handlePassword}>
          <p className="text-section-title">Password</p>
          <Input
            label="Current password"
            type="password"
            autoComplete="current-password"
            value={currentPassword}
            onChange={(event) => setCurrentPassword(event.target.value)}
          />
          <Input
            label="New password"
            type="password"
            autoComplete="new-password"
            hint="At least 12 characters"
            value={newPassword}
            onChange={(event) => setNewPassword(event.target.value)}
          />
          <div className="flex items-center gap-3">
            <Button
              type="submit"
              variant="secondary"
              isLoading={changePassword.isPending}
              disabled={currentPassword.length === 0 || newPassword.length === 0}
            >
              Change password
            </Button>
            {passwordMessage ? (
              <span className="text-label text-status-up">{passwordMessage}</span>
            ) : null}
            {passwordError ? (
              <span className="text-label text-status-down">{passwordError}</span>
            ) : null}
          </div>
        </form>
      </Card>
    </div>
  )
}
