import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { Button, Card, QueryErrors } from '@/components'
import {
  deleteAlertChannel,
  fetchAlertChannels,
  fetchDeliveryHealth,
  saveAlertChannel,
  testAlertChannel,
} from '@/services/alerts'
import type { AlertProvider, AlertRoute } from '@/types/alert'
import { formatShortTime } from '@/utils/format'

const ROUTES: { value: AlertRoute; label: string }[] = [
  { value: 'email', label: 'Email' },
  { value: 'chat', label: 'Chat' },
  { value: 'page', label: 'Page' },
  { value: 'recovery', label: 'Recovery' },
]

const PROVIDERS: { value: AlertProvider; label: string }[] = [
  { value: 'smtp', label: 'SMTP email' },
  { value: 'telegram', label: 'Telegram' },
  { value: 'teams', label: 'Microsoft Teams' },
  { value: 'slack', label: 'Slack' },
  { value: 'webhook', label: 'Webhook' },
  { value: 'sms_webhook', label: 'SMS gateway webhook' },
]

const CONFIG_EXAMPLES: Record<AlertProvider, string> = {
  smtp: '{"host":"smtp.example.com","port":587,"sender":"monitor@example.com","recipient":"ops@example.com","username":"...","password":"...","starttls":true}',
  telegram: '{"bot_token":"...","chat_id":"..."}',
  teams: '{"url":"https://..."}',
  slack: '{"url":"https://..."}',
  webhook: '{"url":"https://...","headers":{"Authorization":"Bearer ..."}}',
  sms_webhook: '{"url":"https://...","recipient":"+15551234567"}',
}

const INPUT = 'h-9 rounded-control border border-control-border bg-surface px-3 text-body text-ink'
const TEXTAREA =
  'min-h-28 rounded-control border border-control-border bg-surface p-3 font-mono text-table text-ink'

function isJsonObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

export function AlertChannelSettings() {
  const [route, setRoute] = useState<AlertRoute>('email')
  const [provider, setProvider] = useState<AlertProvider>('smtp')
  const [name, setName] = useState('Email notifications')
  const [configText, setConfigText] = useState('')
  const [quietStart, setQuietStart] = useState('')
  const [quietEnd, setQuietEnd] = useState('')
  const [timezone, setTimezone] = useState('UTC')
  const [enabled, setEnabled] = useState(true)
  const [formError, setFormError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const queryClient = useQueryClient()
  const channels = useQuery({ queryKey: ['alert-channels'], queryFn: fetchAlertChannels })
  const health = useQuery({
    queryKey: ['alert-delivery-health'],
    queryFn: fetchDeliveryHealth,
    refetchInterval: 15_000,
  })

  const save = useMutation({
    mutationFn: () => {
      let config: unknown
      try {
        config = JSON.parse(configText)
      } catch {
        throw new Error('Channel configuration must be valid JSON.')
      }
      if (!isJsonObject(config)) {
        throw new Error('Channel configuration must be a JSON object.')
      }
      return saveAlertChannel(route, {
        name,
        provider,
        config,
        enabled,
        quiet_start: quietStart || null,
        quiet_end: quietEnd || null,
        timezone,
      })
    },
    onSuccess: async () => {
      setConfigText('')
      setFormError(null)
      setNotice('Channel saved.')
      await queryClient.invalidateQueries({ queryKey: ['alert-channels'] })
    },
    onError: (error: Error) => {
      setNotice(null)
      setFormError(error.message)
    },
  })

  const test = useMutation({
    mutationFn: testAlertChannel,
    onSuccess: () => {
      setFormError(null)
      setNotice('Test notification sent.')
    },
    onError: (error: Error) => {
      setNotice(null)
      setFormError(error.message)
    },
  })

  const remove = useMutation({
    mutationFn: deleteAlertChannel,
    onSuccess: async () => {
      setNotice('Channel deleted.')
      await queryClient.invalidateQueries({ queryKey: ['alert-channels'] })
      await queryClient.invalidateQueries({ queryKey: ['alert-delivery-health'] })
    },
    onError: (error: Error) => {
      setNotice(null)
      setFormError(error.message)
    },
  })

  const pendingCount = health.data?.counts.pending ?? 0
  const failedCount = health.data?.counts.failed ?? 0

  return (
    <section className="flex flex-col gap-3" aria-labelledby="alert-channel-heading">
      <div>
        <h2 id="alert-channel-heading" className="text-card-title">
          Notification delivery
        </h2>
        <p className="text-label text-muted">
          Configure one destination per route. Credentials are encrypted on the server and never
          returned to this page.
        </p>
      </div>

      <QueryErrors
        items={[
          {
            resource: 'notification channels',
            isError: channels.isError,
            error: channels.error,
            onRetry: () => void channels.refetch(),
          },
          {
            resource: 'delivery health',
            isError: health.isError,
            error: health.error,
            onRetry: () => void health.refetch(),
          },
        ]}
      />

      <Card>
        <div className="flex flex-wrap gap-x-6 gap-y-2 text-label">
          <span>Queued: {pendingCount}</span>
          <span className={failedCount > 0 ? 'text-status-down' : ''}>Failed: {failedCount}</span>
          <span>
            Last sent:{' '}
            {health.data?.latest_sent_at ? formatShortTime(health.data.latest_sent_at) : 'Never'}
          </span>
        </div>
      </Card>

      {channels.data?.length ? (
        <div className="grid gap-2 md:grid-cols-2">
          {channels.data.map((channel) => (
            <Card key={channel.route}>
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="font-medium">{channel.name}</p>
                  <p className="text-label text-muted">
                    {channel.route} · {channel.provider} ·{' '}
                    {channel.enabled ? 'enabled' : 'disabled'}
                  </p>
                  {channel.quiet_start && channel.quiet_end ? (
                    <p className="text-label text-muted">
                      Quiet hours {channel.quiet_start}–{channel.quiet_end} ({channel.timezone})
                    </p>
                  ) : null}
                </div>
                <div className="flex gap-2">
                  <Button
                    variant="secondary"
                    disabled={!channel.enabled || !channel.configured || test.isPending}
                    onClick={() => test.mutate(channel.route)}
                  >
                    Test
                  </Button>
                  <Button
                    variant="destructive"
                    disabled={remove.isPending}
                    onClick={() => remove.mutate(channel.route)}
                  >
                    Delete
                  </Button>
                </div>
              </div>
            </Card>
          ))}
        </div>
      ) : null}

      <Card>
        <form
          className="grid gap-3 md:grid-cols-2"
          onSubmit={(event) => {
            event.preventDefault()
            setNotice(null)
            save.mutate()
          }}
        >
          <label className="flex flex-col gap-1 text-label font-medium">
            Route
            <select
              className={INPUT}
              value={route}
              onChange={(event) => setRoute(event.target.value as AlertRoute)}
            >
              {ROUTES.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-label font-medium">
            Provider
            <select
              className={INPUT}
              value={provider}
              onChange={(event) => setProvider(event.target.value as AlertProvider)}
            >
              {PROVIDERS.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-label font-medium">
            Channel name
            <input
              className={INPUT}
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </label>
          <label className="flex items-center gap-2 text-label">
            <input
              type="checkbox"
              checked={enabled}
              onChange={(event) => setEnabled(event.target.checked)}
            />
            Enabled
          </label>
          <label className="flex flex-col gap-1 text-label font-medium md:col-span-2">
            Provider configuration (JSON)
            <textarea
              className={TEXTAREA}
              value={configText}
              onChange={(event) => setConfigText(event.target.value)}
              placeholder={CONFIG_EXAMPLES[provider]}
              spellCheck={false}
              required
            />
          </label>
          <label className="flex flex-col gap-1 text-label font-medium">
            Quiet hours start
            <input
              className={INPUT}
              type="time"
              value={quietStart}
              onChange={(event) => setQuietStart(event.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1 text-label font-medium">
            Quiet hours end
            <input
              className={INPUT}
              type="time"
              value={quietEnd}
              onChange={(event) => setQuietEnd(event.target.value)}
            />
          </label>
          <label className="flex flex-col gap-1 text-label font-medium">
            Time zone
            <input
              className={INPUT}
              value={timezone}
              onChange={(event) => setTimezone(event.target.value)}
              placeholder="UTC or Europe/London"
            />
          </label>
          <div className="flex items-end">
            <Button type="submit" isLoading={save.isPending}>
              Save channel
            </Button>
          </div>
          {formError ? (
            <p className="text-label text-status-down md:col-span-2" role="alert">
              {formError}
            </p>
          ) : null}
          {notice ? (
            <p className="text-label text-muted md:col-span-2" role="status">
              {notice}
            </p>
          ) : null}
        </form>
      </Card>
    </section>
  )
}
