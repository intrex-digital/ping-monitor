import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'

import { AppLayout } from '@/app/AppLayout'
import { Button, Card, Input } from '@/components'
import { ApiError } from '@/services/api'
import { logout } from '@/services/auth'
import type { Settings } from '@/types/monitoring'

import { useChangePassword, useSaveSettings, useSettings } from './useSettings'

const FIELDS: { key: keyof Settings; label: string; hint: string; step: string }[] = [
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
      await save.mutateAsync(effective)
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
      setPasswordMessage('Password changed. Signing out…')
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
    <AppLayout title="Settings">
      <div className="flex max-w-xl flex-col gap-4">
        <Card>
          <form className="flex flex-col gap-3" onSubmit={handleSave}>
            <p className="text-section-title">Monitoring</p>

            {effective === null ? (
              <p className="text-body text-muted">Loading…</p>
            ) : (
              FIELDS.map((field) => (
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
              ))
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
    </AppLayout>
  )
}
