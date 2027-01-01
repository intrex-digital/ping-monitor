import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Activity,
  Check,
  Clock,
  Download,
  ExternalLink,
  Eye,
  EyeOff,
  Globe,
  Power,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  SlidersHorizontal,
  TriangleAlert,
} from 'lucide-react'
import { useNavigate } from 'react-router-dom'

import { Badge, Button, Card, Input, QueryErrors } from '@/components'
import { AlertChannelSettings } from '@/features/alerts/AlertChannelSettings'
import { ApiError } from '@/services/api'
import { logout } from '@/services/auth'
import {
  applySystemUpdate,
  checkForUpdates,
  fetchMonitoringStatus,
  startMonitoring,
  stopMonitoring,
} from '@/services/monitoring'
import type { Settings, UpdateApplyResponse, UpdateCheckResponse } from '@/types/monitoring'

import { useChangePassword, useSaveSettings, useSettings } from './useSettings'

type SettingsSection = 'all' | 'monitoring' | 'lookups' | 'security'

type NumericSettingKey =
  | 'interval_seconds'
  | 'retry_seconds'
  | 'timeout_ms'
  | 'failure_threshold'
  | 'warning_latency_ms'
  | 'warning_loss_percent'

interface NumericFieldMeta {
  readonly key: NumericSettingKey
  readonly label: string
  readonly hint: string
  readonly step: string
  readonly min: number
  readonly max: number
}

const TIMING_FIELDS: readonly NumericFieldMeta[] = [
  {
    key: 'interval_seconds',
    label: 'Interval (seconds)',
    hint: 'How often each host is pinged (1–3600 s)',
    step: '1',
    min: 1,
    max: 3600,
  },
  {
    key: 'retry_seconds',
    label: 'Retry (seconds)',
    hint: 'Delay before re-checking a suspect host (1–3600 s)',
    step: '0.5',
    min: 1,
    max: 3600,
  },
  {
    key: 'timeout_ms',
    label: 'Timeout (milliseconds)',
    hint: 'Maximum wait for a single ICMP reply (1–60000 ms)',
    step: '50',
    min: 1,
    max: 60000,
  },
  {
    key: 'failure_threshold',
    label: 'Failures before Down',
    hint: 'Consecutive missed replies before marking Down (1–100)',
    step: '1',
    min: 1,
    max: 100,
  },
]

const THRESHOLD_FIELDS: readonly NumericFieldMeta[] = [
  {
    key: 'warning_latency_ms',
    label: 'Warning above (ms)',
    hint: 'Latency threshold that displays a warning indicator (1–60000 ms)',
    step: '10',
    min: 1,
    max: 60000,
  },
  {
    key: 'warning_loss_percent',
    label: 'Warning above (%)',
    hint: 'Packet loss threshold that displays a warning indicator (0–100%)',
    step: '0.5',
    min: 0,
    max: 100,
  },
]

interface MonitoringPreset {
  readonly id: string
  readonly name: string
  readonly summary: string
  readonly values: Pick<Settings, NumericSettingKey>
}

const BALANCED_PRESET: MonitoringPreset = {
  id: 'balanced',
  name: 'Balanced',
  summary: '5s interval · 2s retry · 3 failures',
  values: {
    interval_seconds: 5,
    retry_seconds: 2,
    timeout_ms: 1000,
    failure_threshold: 3,
    warning_latency_ms: 150,
    warning_loss_percent: 2,
  },
}

const MONITORING_PRESETS: readonly MonitoringPreset[] = [
  {
    id: 'fast',
    name: 'Fast',
    summary: '2s interval · 1s retry · 2 failures',
    values: {
      interval_seconds: 2,
      retry_seconds: 1,
      timeout_ms: 800,
      failure_threshold: 2,
      warning_latency_ms: 100,
      warning_loss_percent: 1,
    },
  },
  BALANCED_PRESET,
  {
    id: 'low-noise',
    name: 'Low-noise',
    summary: '15s interval · 5s retry · 5 failures',
    values: {
      interval_seconds: 15,
      retry_seconds: 5,
      timeout_ms: 2000,
      failure_threshold: 5,
      warning_latency_ms: 250,
      warning_loss_percent: 5,
    },
  },
]

const SECTION_TABS: readonly {
  readonly id: SettingsSection
  readonly label: string
  readonly icon: typeof SlidersHorizontal
}[] = [
  { id: 'all', label: 'All settings', icon: SlidersHorizontal },
  { id: 'monitoring', label: 'Monitoring', icon: Activity },
  { id: 'lookups', label: 'Lookup tools', icon: Globe },
  { id: 'security', label: 'Service & security', icon: ShieldCheck },
]

interface SwitchRowProps {
  id: string
  title: string
  description: string
  checked: boolean
  onChange: (checked: boolean) => void
  badge?: string
}

function SwitchRow({ id, title, description, checked, onChange, badge }: SwitchRowProps) {
  return (
    <div
      className={`flex items-start justify-between gap-4 rounded-control border p-3 transition-colors ${
        checked ? 'border-primary/40 bg-background' : 'border-border bg-surface'
      }`}
    >
      <label htmlFor={id} className="min-w-0 flex-1 cursor-pointer">
        <span className="flex flex-wrap items-center gap-2">
          <span className="text-body font-medium text-ink">{title}</span>
          {badge ? (
            <span className="rounded-full bg-background px-2 py-0.5 text-label font-medium text-muted">
              {badge}
            </span>
          ) : null}
        </span>
        <span className="mt-0.5 block text-label text-muted">{description}</span>
      </label>

      <label
        htmlFor={id}
        className="relative mt-0.5 inline-flex shrink-0 cursor-pointer items-center"
      >
        <input
          id={id}
          type="checkbox"
          role="switch"
          className="peer sr-only"
          checked={checked}
          onChange={(event) => onChange(event.target.checked)}
        />
        <span
          aria-hidden="true"
          className="h-6 w-11 rounded-full border border-control-border bg-background transition-colors peer-checked:border-primary peer-checked:bg-primary peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-primary"
        />
        <span
          aria-hidden="true"
          className="pointer-events-none absolute left-0.5 top-0.5 size-5 rounded-full bg-surface shadow-xs transition-transform peer-checked:translate-x-5"
        />
      </label>
    </div>
  )
}

function normalizeSettings(value: Settings): Settings {
  return {
    interval_seconds: value.interval_seconds,
    retry_seconds: value.retry_seconds,
    timeout_ms: value.timeout_ms,
    failure_threshold: value.failure_threshold,
    warning_latency_ms: value.warning_latency_ms,
    warning_loss_percent: value.warning_loss_percent,
    external_lookups: Boolean(value.external_lookups),
    external_http_checks: Boolean(value.external_http_checks),
    rdap_lookups: Boolean(value.rdap_lookups),
    port_scan_remote: Boolean(value.port_scan_remote),
    sntp_server: (value.sntp_server ?? '').trim(),
    dns_resolver: (value.dns_resolver ?? '').trim(),
    dns_resolver_secondary: (value.dns_resolver_secondary ?? '').trim(),
  }
}

function settingsEqual(a: Settings, b: Settings): boolean {
  const left = normalizeSettings(a)
  const right = normalizeSettings(b)
  return (
    left.interval_seconds === right.interval_seconds &&
    left.retry_seconds === right.retry_seconds &&
    left.timeout_ms === right.timeout_ms &&
    left.failure_threshold === right.failure_threshold &&
    left.warning_latency_ms === right.warning_latency_ms &&
    left.warning_loss_percent === right.warning_loss_percent &&
    left.external_lookups === right.external_lookups &&
    left.external_http_checks === right.external_http_checks &&
    left.rdap_lookups === right.rdap_lookups &&
    left.port_scan_remote === right.port_scan_remote &&
    left.sntp_server === right.sntp_server &&
    left.dns_resolver === right.dns_resolver &&
    left.dns_resolver_secondary === right.dns_resolver_secondary
  )
}

function estimateDownSeconds(effective: Settings): number {
  const threshold = Math.max(1, Math.round(effective.failure_threshold))
  const retry = Math.max(0, effective.retry_seconds)
  const timeoutSec = Math.max(0, effective.timeout_ms) / 1000
  return Math.round(((threshold - 1) * retry + timeoutSec) * 10) / 10
}

export function SettingsPage() {
  const settings = useSettings()
  const save = useSaveSettings()
  const changePassword = useChangePassword()
  const queryClient = useQueryClient()
  const navigate = useNavigate()

  const [activeSection, setActiveSection] = useState<SettingsSection>('all')

  // The draft is derived rather than copied by an effect: until the form is touched it is whatever
  // the server returned, and the first interaction starts a local copy.
  const [draft, setDraft] = useState<Settings | null>(null)
  const effective = draft ?? settings.data ?? null
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const monitoringStatus = useQuery({
    queryKey: ['monitoring-status'],
    queryFn: fetchMonitoringStatus,
    refetchInterval: 10_000,
    retry: false,
  })

  const toggleService = useMutation({
    mutationFn: (nextOn: boolean) => (nextOn ? startMonitoring() : stopMonitoring()),
    onSuccess: (updated) => {
      queryClient.setQueryData(['monitoring-status'], updated)
    },
  })

  const [updateCheck, setUpdateCheck] = useState<UpdateCheckResponse | null>(null)
  const [updateApply, setUpdateApply] = useState<UpdateApplyResponse | null>(null)
  const [updateError, setUpdateError] = useState<string | null>(null)

  const checkUpdatesMutation = useMutation({
    mutationFn: checkForUpdates,
    onMutate: () => {
      setUpdateError(null)
      setUpdateApply(null)
    },
    onSuccess: (result) => {
      setUpdateCheck(result)
    },
    onError: (caught) => {
      setUpdateError(
        caught instanceof ApiError ? caught.message : 'Could not check GitHub for updates.',
      )
    },
  })

  const applyUpdateMutation = useMutation({
    mutationFn: applySystemUpdate,
    onMutate: () => {
      setUpdateError(null)
    },
    onSuccess: (result) => {
      setUpdateApply(result)
      if (result.status === 'download_ready' && result.download_url) {
        const link = document.createElement('a')
        link.href = result.download_url
        link.download = result.installer_filename ?? 'PulseMonitor-Setup.exe'
        document.body.appendChild(link)
        link.click()
        link.remove()
      }
    },
    onError: (caught) => {
      setUpdateError(
        caught instanceof ApiError ? caught.message : 'Could not apply the update from GitHub.',
      )
    },
  })

  // DESIGN.md: a success message disappears after four seconds.
  useEffect(() => {
    if (!saved) {
      return
    }
    const timer = setTimeout(() => setSaved(false), 4000)
    return () => clearTimeout(timer)
  }, [saved])

  const [ipinfoTokenInput, setIpinfoTokenInput] = useState('')
  const [clearIpinfoToken, setClearIpinfoToken] = useState(false)
  const [showIpinfoToken, setShowIpinfoToken] = useState(false)

  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [showPasswords, setShowPasswords] = useState(false)
  const [passwordMessage, setPasswordMessage] = useState<string | null>(null)
  const [passwordError, setPasswordError] = useState<string | null>(null)

  const tokenPendingChange = ipinfoTokenInput.trim().length > 0 || clearIpinfoToken
  const isDirty =
    tokenPendingChange ||
    (effective !== null && settings.data !== undefined && !settingsEqual(effective, settings.data))

  const matchingPreset =
    effective === null
      ? null
      : (MONITORING_PRESETS.find((preset) =>
          (Object.keys(preset.values) as NumericSettingKey[]).every(
            (key) => Number(effective[key]) === preset.values[key],
          ),
        )?.id ?? null)

  const showMonitoring = activeSection === 'all' || activeSection === 'monitoring'
  const showLookups = activeSection === 'all' || activeSection === 'lookups'
  const showSecurity = activeSection === 'all' || activeSection === 'security'

  async function handleSave(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (effective === null) {
      return
    }

    setError(null)
    setSaved(false)

    try {
      const payload: Settings = {
        ...effective,
        external_lookups: Boolean(effective.external_lookups),
        external_http_checks: Boolean(effective.external_http_checks),
        rdap_lookups: Boolean(effective.rdap_lookups),
        port_scan_remote: Boolean(effective.port_scan_remote),
        sntp_server: effective.sntp_server ?? '',
        dns_resolver: effective.dns_resolver ?? '',
        dns_resolver_secondary: effective.dns_resolver_secondary ?? '',
      }
      if (ipinfoTokenInput.trim().length > 0) {
        payload.ipinfo_token = ipinfoTokenInput.trim()
      } else if (clearIpinfoToken) {
        payload.ipinfo_token = ''
      }
      const updated = await save.mutateAsync(payload)
      setDraft(updated)
      setIpinfoTokenInput('')
      setClearIpinfoToken(false)
      setSaved(true)
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Could not save the settings.')
    }
  }

  function handleDiscard() {
    setDraft(null)
    setIpinfoTokenInput('')
    setClearIpinfoToken(false)
    setError(null)
    setSaved(false)
  }

  function applyPreset(preset: MonitoringPreset) {
    if (effective === null) {
      return
    }
    setDraft({ ...effective, ...preset.values })
    setSaved(false)
    setError(null)
  }

  async function handlePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setPasswordError(null)
    setPasswordMessage(null)

    if (newPassword !== confirmPassword) {
      setPasswordError('New password and confirmation do not match.')
      return
    }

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

  const serviceRunning = monitoringStatus.data?.state !== 'stopped'
  const passwordLongEnough = newPassword.length >= 12
  const passwordsMatch = confirmPassword.length === 0 || newPassword === confirmPassword
  const anySubLookupConfigured =
    effective !== null &&
    (Boolean(effective.rdap_lookups) ||
      Boolean(effective.port_scan_remote) ||
      Boolean((effective.sntp_server ?? '').trim()) ||
      Boolean((effective.dns_resolver ?? '').trim()) ||
      Boolean((effective.dns_resolver_secondary ?? '').trim()))

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-page-title text-ink">Settings</h1>
          <p className="text-body text-muted">
            Tune monitoring cadence, lookup privacy controls, and service security. Saved changes
            apply immediately.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {isDirty ? (
            <Badge tone="warning">Unsaved changes</Badge>
          ) : saved ? (
            <Badge tone="up">Saved and applied</Badge>
          ) : effective !== null ? (
            <Badge tone="neutral">Synchronized</Badge>
          ) : null}
        </div>
      </div>

      <QueryErrors
        items={[
          {
            resource: 'settings',
            isError: settings.isError,
            error: settings.error,
            onRetry: () => void settings.refetch(),
          },
          {
            resource: 'monitoring status',
            isError: monitoringStatus.isError,
            error: monitoringStatus.error,
            onRetry: () => void monitoringStatus.refetch(),
          },
        ]}
      />

      <div
        role="tablist"
        aria-label="Settings sections"
        className="flex flex-wrap gap-1.5 rounded-card border border-border bg-surface p-1.5"
      >
        {SECTION_TABS.map((tab) => {
          const Icon = tab.icon
          const selected = activeSection === tab.id
          return (
            <button
              key={tab.id}
              type="button"
              role="tab"
              aria-selected={selected}
              onClick={() => setActiveSection(tab.id)}
              className={`inline-flex h-9 items-center gap-2 rounded-control px-3 text-body transition-colors ${
                selected ? 'bg-background font-medium text-primary' : 'text-ink hover:bg-background'
              }`}
            >
              <Icon aria-hidden="true" className="size-4 text-accent" />
              {tab.label}
            </button>
          )
        })}
      </div>

      <div
        className={`grid w-full gap-4 lg:items-start ${
          showSecurity && (showMonitoring || showLookups) ? 'lg:grid-cols-3' : 'grid-cols-1'
        }`}
      >
        {showMonitoring || showLookups ? (
          <form
            className={`flex flex-col gap-4 ${showSecurity ? 'lg:col-span-2' : ''}`}
            onSubmit={handleSave}
            noValidate
          >
            {effective === null ? (
              <Card>
                <p className="text-body text-muted">Loading settings...</p>
              </Card>
            ) : (
              <>
                {showMonitoring ? (
                  <Card className="flex flex-col gap-4">
                    <div className="flex flex-wrap items-start justify-between gap-2 border-b border-border pb-3">
                      <div>
                        <h2 className="flex items-center gap-2 text-section-title text-ink">
                          <Activity aria-hidden="true" className="size-5 text-accent" />
                          Monitoring &amp; Thresholds
                        </h2>
                        <p className="mt-0.5 text-label text-muted">
                          Control probe timing, down detection sensitivity, and dashboard warning
                          thresholds.
                        </p>
                      </div>
                      <Button
                        type="button"
                        variant="ghost"
                        onClick={() => applyPreset(BALANCED_PRESET)}
                      >
                        <RotateCcw aria-hidden="true" className="size-4" />
                        Restore defaults
                      </Button>
                    </div>

                    <div>
                      <p className="text-label font-medium text-ink">Quick timing presets</p>
                      <div className="mt-2 grid gap-2 sm:grid-cols-3">
                        {MONITORING_PRESETS.map((preset) => {
                          const active = matchingPreset === preset.id
                          return (
                            <button
                              key={preset.id}
                              type="button"
                              aria-pressed={active}
                              onClick={() => applyPreset(preset)}
                              className={`flex flex-col items-start rounded-control border p-2.5 text-left transition-colors ${
                                active
                                  ? 'border-primary bg-background text-primary'
                                  : 'border-border bg-surface text-ink hover:bg-background'
                              }`}
                            >
                              <span className="flex w-full items-center justify-between text-body font-medium">
                                {preset.name}
                                {active ? <Check aria-hidden="true" className="size-4" /> : null}
                              </span>
                              <span className="mt-0.5 text-label text-muted">{preset.summary}</span>
                            </button>
                          )
                        })}
                      </div>
                    </div>

                    <div className="grid gap-4 md:grid-cols-2">
                      <div className="flex flex-col gap-3 rounded-control border border-border bg-background/50 p-3">
                        <p className="text-body font-medium text-ink">Probe timing</p>
                        {TIMING_FIELDS.map((field) => (
                          <Input
                            key={field.key}
                            label={field.label}
                            hint={field.hint}
                            type="number"
                            min={field.min}
                            max={field.max}
                            step={field.step}
                            value={String(effective[field.key])}
                            onChange={(event) => {
                              setDraft({
                                ...effective,
                                [field.key]: Number(event.target.value),
                              })
                              setSaved(false)
                            }}
                          />
                        ))}
                      </div>

                      <div className="flex flex-col justify-between gap-3 rounded-control border border-border bg-background/50 p-3">
                        <div className="flex flex-col gap-3">
                          <p className="text-body font-medium text-ink">Warning thresholds</p>
                          {THRESHOLD_FIELDS.map((field) => (
                            <Input
                              key={field.key}
                              label={field.label}
                              hint={field.hint}
                              type="number"
                              min={field.min}
                              max={field.max}
                              step={field.step}
                              value={String(effective[field.key])}
                              onChange={(event) => {
                                setDraft({
                                  ...effective,
                                  [field.key]: Number(event.target.value),
                                })
                                setSaved(false)
                              }}
                            />
                          ))}
                        </div>

                        <div className="rounded-control border border-border bg-surface p-3">
                          <div className="flex items-center gap-1.5 text-label font-medium text-ink">
                            <Clock aria-hidden="true" className="size-3.5 text-accent" />
                            Estimated time to Down
                          </div>
                          <p className="mt-1 font-mono text-body font-semibold text-primary">
                            ~{estimateDownSeconds(effective)} s
                          </p>
                          <p className="mt-0.5 text-label text-muted">
                            After 1 initial missed reply plus{' '}
                            {Math.max(0, Math.round(effective.failure_threshold) - 1)} retry attempt
                            {Math.round(effective.failure_threshold) - 1 === 1 ? '' : 's'} at{' '}
                            {effective.retry_seconds}s intervals.
                          </p>
                        </div>
                      </div>
                    </div>
                  </Card>
                ) : null}

                {showLookups ? (
                  <Card className="flex flex-col gap-4">
                    <div className="flex flex-wrap items-start justify-between gap-2 border-b border-border pb-3">
                      <div>
                        <h2 className="flex items-center gap-2 text-section-title text-ink">
                          <Globe aria-hidden="true" className="size-5 text-accent" />
                          Network Lookup Tools
                        </h2>
                        <p className="mt-0.5 text-label text-muted">
                          Outbound lookups are disabled by default for air-gapped networks. Enabling
                          them sends queried targets to third-party registries.
                        </p>
                      </div>
                      <Badge tone={effective.external_lookups ? 'up' : 'neutral'}>
                        {effective.external_lookups ? 'Outbound Enabled' : 'Air-gapped'}
                      </Badge>
                    </div>

                    <div className="flex flex-wrap gap-2">
                      <Button
                        type="button"
                        variant={!effective.external_lookups ? 'secondary' : 'ghost'}
                        onClick={() => {
                          setDraft({
                            ...effective,
                            external_lookups: false,
                            external_http_checks: false,
                            rdap_lookups: false,
                            port_scan_remote: false,
                          })
                          setSaved(false)
                        }}
                      >
                        Air-gapped mode (all off)
                      </Button>
                      <Button
                        type="button"
                        variant={
                          effective.external_lookups && effective.rdap_lookups
                            ? 'secondary'
                            : 'ghost'
                        }
                        onClick={() => {
                          setDraft({
                            ...effective,
                            external_lookups: true,
                            rdap_lookups: true,
                          })
                          setSaved(false)
                        }}
                      >
                        Enable standard external diagnostics
                      </Button>
                    </div>

                    <div className="flex flex-col gap-2.5">
                      <SwitchRow
                        id="setting-external-lookups"
                        title="Enable external lookups"
                        description="Master switch for outbound MX, SNTP, RouteViews BGP, IP Lookup and Domain Whois queries."
                        badge="Master"
                        checked={Boolean(effective.external_lookups)}
                        onChange={(checked) => {
                          setDraft({ ...effective, external_lookups: checked })
                          setSaved(false)
                        }}
                      />

                      <SwitchRow
                        id="setting-external-http-checks"
                        title="Allow external service checks"
                        description="Allows HTTPS, DNS, SMTP, TLS and RDAP service checks to contact public internet targets. Local/private targets remain available."
                        checked={Boolean(effective.external_http_checks)}
                        onChange={(checked) => {
                          setDraft({ ...effective, external_http_checks: checked })
                          setSaved(false)
                        }}
                      />

                      {!effective.external_lookups && anySubLookupConfigured ? (
                        <div className="flex flex-wrap items-center justify-between gap-2 rounded-control border border-border bg-status-warning-bg px-3 py-2 text-label text-status-warning">
                          <span className="flex items-center gap-1.5">
                            <TriangleAlert aria-hidden="true" className="size-4 shrink-0" />
                            Sub-options or servers are configured, but outbound tools stay blocked
                            while the master switch is off.
                          </span>
                          <button
                            type="button"
                            className="font-semibold underline hover:no-underline"
                            onClick={() => {
                              setDraft({ ...effective, external_lookups: true })
                              setSaved(false)
                            }}
                          >
                            Turn master on
                          </button>
                        </div>
                      ) : null}

                      <SwitchRow
                        id="setting-rdap-lookups"
                        title="Enable RDAP & Domain Whois"
                        description="Allows registration lookups for IP Lookup, Domain Whois and BGP ASN Info/Whois."
                        checked={Boolean(effective.rdap_lookups)}
                        onChange={(checked) => {
                          setDraft({ ...effective, rdap_lookups: checked })
                          setSaved(false)
                        }}
                      />

                      <SwitchRow
                        id="setting-port-scan-remote"
                        title="Allow remote port scans"
                        description="Authorised targets only. Permits Port Scanner to probe public IP addresses."
                        badge="Restricted"
                        checked={Boolean(effective.port_scan_remote)}
                        onChange={(checked) => {
                          setDraft({ ...effective, port_scan_remote: checked })
                          setSaved(false)
                        }}
                      />
                    </div>

                    <div className="grid gap-3 md:grid-cols-2">
                      <div className="md:col-span-2">
                        <Input
                          label="SNTP time server"
                          hint="Hostname or IP of the default NTP server for SNTP checks (e.g. pool.ntp.org or an internal DC)"
                          placeholder="pool.ntp.org"
                          value={effective.sntp_server ?? ''}
                          onChange={(event) => {
                            setDraft({ ...effective, sntp_server: event.target.value })
                            setSaved(false)
                          }}
                        />
                      </div>

                      <Input
                        label="MX DNS resolver (Primary)"
                        hint="Primary DNS server IP or hostname for MX and DNS lookups (e.g. 1.1.1.1); leave blank for system resolver"
                        placeholder="1.1.1.1"
                        value={effective.dns_resolver ?? ''}
                        onChange={(event) => {
                          setDraft({ ...effective, dns_resolver: event.target.value })
                          setSaved(false)
                        }}
                      />

                      <Input
                        label="MX DNS resolver (Secondary)"
                        hint="Fallback DNS server used automatically if the primary resolver times out or fails (e.g. 8.8.8.8)"
                        placeholder="8.8.8.8"
                        value={effective.dns_resolver_secondary ?? ''}
                        onChange={(event) => {
                          setDraft({ ...effective, dns_resolver_secondary: event.target.value })
                          setSaved(false)
                        }}
                      />
                    </div>

                    <div className="rounded-control border border-border bg-background/50 p-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <p className="text-body font-medium text-ink">IPinfo.io API token</p>
                          <p className="text-label text-muted">
                            Enables IPinfo Lite (unlimited ASN, AS domain, country &amp; continent)
                            alongside IPinfo Free JSON (city, region, coordinates &amp; timezone) in
                            IP Lookup. Stored encrypted with Windows DPAPI.
                          </p>
                        </div>
                        <Badge
                          tone={
                            clearIpinfoToken
                              ? 'warning'
                              : effective.ipinfo_configured
                                ? 'up'
                                : 'neutral'
                          }
                        >
                          {clearIpinfoToken
                            ? 'Will remove on save'
                            : effective.ipinfo_configured
                              ? 'Token configured'
                              : 'Not configured'}
                        </Badge>
                      </div>

                      <div className="mt-3 flex flex-wrap items-end gap-2">
                        <div className="min-w-60 flex-1">
                          <Input
                            label="Token"
                            type={showIpinfoToken ? 'text' : 'password'}
                            autoComplete="off"
                            placeholder={
                              effective.ipinfo_configured
                                ? 'Enter new token to replace saved token'
                                : 'Enter IPinfo.io token'
                            }
                            value={ipinfoTokenInput}
                            onChange={(event) => {
                              setIpinfoTokenInput(event.target.value)
                              setClearIpinfoToken(false)
                              setSaved(false)
                            }}
                          />
                        </div>
                        <button
                          type="button"
                          className="inline-flex h-9 items-center justify-center rounded-control border border-border bg-surface px-2.5 text-ink hover:bg-background"
                          aria-label={showIpinfoToken ? 'Hide IPinfo token' : 'Show IPinfo token'}
                          onClick={() => setShowIpinfoToken((prev) => !prev)}
                        >
                          {showIpinfoToken ? (
                            <EyeOff aria-hidden="true" className="size-4" />
                          ) : (
                            <Eye aria-hidden="true" className="size-4" />
                          )}
                        </button>
                        {effective.ipinfo_configured && !clearIpinfoToken ? (
                          <Button
                            type="button"
                            variant="ghost"
                            onClick={() => {
                              setClearIpinfoToken(true)
                              setIpinfoTokenInput('')
                              setSaved(false)
                            }}
                          >
                            Remove saved token
                          </Button>
                        ) : null}
                      </div>
                    </div>
                  </Card>
                ) : null}

                <Card className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex flex-wrap items-center gap-3">
                    <Button type="submit" isLoading={save.isPending} disabled={effective === null}>
                      Save settings
                    </Button>
                    <Button
                      type="button"
                      variant="secondary"
                      disabled={!isDirty || save.isPending}
                      onClick={handleDiscard}
                    >
                      Discard changes
                    </Button>
                    {saved ? (
                      <span className="text-label font-medium text-status-up">
                        Saved and applied.
                      </span>
                    ) : null}
                    {error ? <span className="text-label text-status-down">{error}</span> : null}
                  </div>
                  {isDirty ? (
                    <span className="text-label text-muted">
                      Changes take effect immediately after saving.
                    </span>
                  ) : null}
                </Card>
              </>
            )}
          </form>
        ) : null}

        {showSecurity ? (
          <div className="flex flex-col gap-4">
            <Card className="flex flex-col gap-3">
              <div className="flex items-center justify-between gap-2">
                <h2 className="flex items-center gap-2 text-section-title text-ink">
                  <Power aria-hidden="true" className="size-5 text-accent" />
                  Monitoring Service
                </h2>
                {monitoringStatus.data ? (
                  <Badge tone={serviceRunning ? 'up' : 'down'}>
                    {serviceRunning
                      ? monitoringStatus.data.state === 'starting'
                        ? 'Starting'
                        : 'Running'
                      : 'Stopped'}
                  </Badge>
                ) : null}
              </div>

              <p className="text-label text-muted">
                Pause or resume background pinging without stopping the web dashboard or network
                lookup tools.
              </p>

              {monitoringStatus.data ? (
                <div className="flex items-center justify-between rounded-control border border-border bg-background px-3 py-2 text-label">
                  <span className="text-muted">Scheduled hosts</span>
                  <span className="font-mono font-semibold text-ink">
                    {monitoringStatus.data.hosts}
                  </span>
                </div>
              ) : null}

              <Button
                type="button"
                variant={serviceRunning ? 'secondary' : 'primary'}
                isLoading={toggleService.isPending}
                disabled={!monitoringStatus.data}
                onClick={() => toggleService.mutate(!serviceRunning)}
              >
                <Power aria-hidden="true" className="size-4" />
                {serviceRunning ? 'Turn monitoring off' : 'Turn monitoring on'}
              </Button>
            </Card>

            <Card className="flex flex-col gap-3">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
                <div>
                  <h2 className="flex items-center gap-2 text-section-title text-ink">
                    <RefreshCw aria-hidden="true" className="size-5 text-accent" />
                    Application Updates
                  </h2>
                  <p className="mt-0.5 text-label text-muted">
                    Check GitHub releases for new versions and pull code or download the latest
                    installer.
                  </p>
                </div>
                {updateCheck ? (
                  <Badge tone={updateCheck.update_available ? 'warning' : 'up'}>
                    {updateCheck.update_available
                      ? `Update available: v${updateCheck.latest_version}`
                      : `Up to date (v${updateCheck.current_version})`}
                  </Badge>
                ) : null}
              </div>

              {updateCheck ? (
                <div className="flex flex-col gap-2 rounded-control border border-border bg-background p-3 text-label">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-muted">
                      Installed:{' '}
                      <strong className="font-mono text-ink">v{updateCheck.current_version}</strong>{' '}
                      · Latest:{' '}
                      <strong className="font-mono text-ink">v{updateCheck.latest_version}</strong>
                    </span>
                    <a
                      href={updateCheck.release_url}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
                    >
                      {updateCheck.release_name}
                      <ExternalLink aria-hidden="true" className="size-3.5" />
                    </a>
                  </div>
                  {updateCheck.update_available && updateCheck.release_notes ? (
                    <pre className="max-h-32 overflow-y-auto whitespace-pre-wrap rounded border border-border bg-surface p-2 font-sans text-label text-ink">
                      {updateCheck.release_notes}
                    </pre>
                  ) : null}
                </div>
              ) : null}

              {updateApply ? (
                <div className="flex flex-col gap-2 rounded-control border border-primary/40 bg-background p-3 text-label">
                  <p className="font-medium text-ink">{updateApply.message}</p>
                  {updateApply.download_url ? (
                    <a
                      href={updateApply.download_url}
                      download={updateApply.installer_filename ?? 'PulseMonitor-Setup.exe'}
                      className="inline-flex w-fit items-center gap-1.5 font-medium text-primary hover:underline"
                    >
                      <Download aria-hidden="true" className="size-4" />
                      Download {updateApply.installer_filename ?? 'PulseMonitor-Setup.exe'}
                    </a>
                  ) : null}
                </div>
              ) : null}

              {updateError ? (
                <p role="alert" className="text-label text-status-down">
                  {updateError}
                </p>
              ) : null}

              <div className="flex flex-wrap items-center gap-2">
                <Button
                  type="button"
                  variant="secondary"
                  isLoading={checkUpdatesMutation.isPending}
                  onClick={() => checkUpdatesMutation.mutate()}
                >
                  <RefreshCw aria-hidden="true" className="size-4" />
                  Check for updates
                </Button>
                {updateCheck?.update_available ? (
                  <Button
                    type="button"
                    variant="primary"
                    isLoading={applyUpdateMutation.isPending}
                    onClick={() => applyUpdateMutation.mutate()}
                  >
                    <Download aria-hidden="true" className="size-4" />
                    {updateCheck.install_mode === 'source'
                      ? 'Update from GitHub'
                      : 'Download & update'}
                  </Button>
                ) : null}
              </div>
            </Card>

            <Card>
              <form className="flex flex-col gap-3" onSubmit={handlePassword}>
                <div className="flex items-center justify-between gap-2 border-b border-border pb-3">
                  <div>
                    <h2 className="flex items-center gap-2 text-section-title text-ink">
                      <ShieldCheck aria-hidden="true" className="size-5 text-accent" />
                      Administrator Password
                    </h2>
                    <p className="mt-0.5 text-label text-muted">
                      Updating the password signs out all active sessions.
                    </p>
                  </div>
                  <button
                    type="button"
                    className="inline-flex size-8 items-center justify-center rounded-control border border-border text-ink hover:bg-background"
                    aria-label={showPasswords ? 'Hide passwords' : 'Show passwords'}
                    onClick={() => setShowPasswords((prev) => !prev)}
                  >
                    {showPasswords ? (
                      <EyeOff aria-hidden="true" className="size-4" />
                    ) : (
                      <Eye aria-hidden="true" className="size-4" />
                    )}
                  </button>
                </div>

                <Input
                  label="Current password"
                  type={showPasswords ? 'text' : 'password'}
                  autoComplete="current-password"
                  value={currentPassword}
                  onChange={(event) => setCurrentPassword(event.target.value)}
                />
                <Input
                  label="New password"
                  type={showPasswords ? 'text' : 'password'}
                  autoComplete="new-password"
                  hint="Minimum 12 characters"
                  value={newPassword}
                  onChange={(event) => setNewPassword(event.target.value)}
                />
                <Input
                  label="Confirm new password"
                  type={showPasswords ? 'text' : 'password'}
                  autoComplete="new-password"
                  error={!passwordsMatch ? 'Passwords do not match' : undefined}
                  value={confirmPassword}
                  onChange={(event) => setConfirmPassword(event.target.value)}
                />

                {newPassword.length > 0 ? (
                  <div className="flex items-center justify-between rounded-control border border-border bg-background px-3 py-2 text-label">
                    <span className="text-muted">Length requirement (12+ chars)</span>
                    <span
                      className={
                        passwordLongEnough
                          ? 'font-medium text-status-up'
                          : 'font-medium text-status-warning'
                      }
                    >
                      {newPassword.length} / 12
                    </span>
                  </div>
                ) : null}

                <div className="flex flex-wrap items-center gap-3">
                  <Button
                    type="submit"
                    variant="secondary"
                    isLoading={changePassword.isPending}
                    disabled={
                      currentPassword.length === 0 ||
                      newPassword.length < 12 ||
                      confirmPassword.length === 0 ||
                      !passwordsMatch
                    }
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
        ) : null}
      </div>
      {showMonitoring ? <AlertChannelSettings /> : null}
    </div>
  )
}
