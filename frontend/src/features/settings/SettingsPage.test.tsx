import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { SettingsPage } from '@/features/settings/SettingsPage'
import type { Settings } from '@/types/monitoring'

const BASE_SETTINGS: Settings = {
  interval_seconds: 5,
  retry_seconds: 2,
  timeout_ms: 1000,
  failure_threshold: 3,
  warning_latency_ms: 150,
  warning_loss_percent: 2,
  external_lookups: false,
  rdap_lookups: false,
  port_scan_remote: false,
  sntp_server: '',
  dns_resolver: '',
}

function renderSettings() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <SettingsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

function mockSettingsApi(initial: Settings = BASE_SETTINGS) {
  let monitoringRunning = true

  return vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
    const url = typeof input === 'string' ? input : input.toString()
    if (url.endsWith('/api/settings') && (!init?.method || init.method === 'GET')) {
      return new Response(JSON.stringify(initial), { status: 200 })
    }
    if (url.endsWith('/api/settings') && init?.method === 'PUT') {
      const body = JSON.parse(String(init.body)) as Settings
      return new Response(JSON.stringify(body), { status: 200 })
    }
    if (url.endsWith('/api/monitoring/status')) {
      return new Response(
        JSON.stringify({
          running: monitoringRunning,
          state: monitoringRunning ? 'running' : 'stopped',
          hosts: 4,
          last_error: null,
        }),
        { status: 200 },
      )
    }
    if (url.endsWith('/api/monitoring/stop')) {
      monitoringRunning = false
      return new Response(
        JSON.stringify({ running: false, state: 'stopped', hosts: 4, last_error: null }),
        { status: 200 },
      )
    }
    if (url.endsWith('/api/monitoring/start')) {
      monitoringRunning = true
      return new Response(
        JSON.stringify({ running: true, state: 'running', hosts: 4, last_error: null }),
        { status: 200 },
      )
    }
    return new Response('{}', { status: 404 })
  })
}

describe('SettingsPage', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('allows toggling external lookup settings and saving them', async () => {
    const fetchMock = mockSettingsApi()

    const user = userEvent.setup()
    renderSettings()

    const masterToggle = await screen.findByLabelText(/Enable external lookups/i)
    const rdapToggle = screen.getByLabelText(/Enable RDAP/i)
    const sntpInput = screen.getByLabelText(/SNTP time server/i)
    const tokenInput = screen.getByLabelText('Token')

    expect(masterToggle).not.toBeChecked()
    await user.click(masterToggle)
    await user.click(rdapToggle)
    await user.type(sntpInput, 'pool.ntp.org')
    await user.type(tokenInput, 'test-ipinfo-token')
    await user.click(screen.getByRole('button', { name: 'Save settings' }))

    await waitFor(() => expect(screen.getByText('Saved and applied.')).toBeInTheDocument())
    const putCall = fetchMock.mock.calls.find(
      ([u, init]) => String(u).endsWith('/api/settings') && init?.method === 'PUT',
    )
    expect(putCall).toBeDefined()
    const sent = JSON.parse(String(putCall?.[1]?.body)) as Settings
    expect(sent.external_lookups).toBe(true)
    expect(sent.rdap_lookups).toBe(true)
    expect(sent.sntp_server).toBe('pool.ntp.org')
    expect(sent.ipinfo_token).toBe('test-ipinfo-token')
  })

  it('filters sections with tabs, applies timing presets, and discards unsaved edits', async () => {
    mockSettingsApi()
    const user = userEvent.setup()
    renderSettings()

    await screen.findByRole('button', { name: /Fast/i })
    expect(screen.getByText('~5 s')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Fast/i }))
    expect(screen.getByText('Unsaved changes')).toBeInTheDocument()
    expect(screen.getByText('~1.8 s')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Discard changes' }))
    expect(screen.getByText('~5 s')).toBeInTheDocument()
    expect(screen.queryByText('Unsaved changes')).not.toBeInTheDocument()

    await user.click(screen.getByRole('tab', { name: 'Lookup tools' }))
    expect(screen.getByLabelText(/Enable external lookups/i)).toBeInTheDocument()
    expect(
      screen.queryByRole('heading', { name: 'Monitoring & Thresholds' }),
    ).not.toBeInTheDocument()
    expect(
      screen.queryByRole('heading', { name: 'Administrator Password' }),
    ).not.toBeInTheDocument()
  })

  it('toggles monitoring service and validates password confirmation', async () => {
    mockSettingsApi()
    const user = userEvent.setup()
    renderSettings()

    const stopBtn = await screen.findByRole('button', { name: 'Turn monitoring off' })
    await user.click(stopBtn)
    await screen.findByRole('button', { name: 'Turn monitoring on' })
    expect(screen.getByText('Stopped')).toBeInTheDocument()

    await user.type(screen.getByLabelText('Current password'), 'current-secret-1')
    await user.type(screen.getByLabelText('New password'), 'new-secret-password-1')
    await user.type(screen.getByLabelText('Confirm new password'), 'mismatch-password')

    expect(screen.getByText('Passwords do not match')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Change password' })).toBeDisabled()
  })
})
