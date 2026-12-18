import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { SettingsPage } from '@/features/settings/SettingsPage'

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

describe('SettingsPage', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('allows toggling external lookup settings and saving them', async () => {
    const initial = {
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

    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : input.toString()
      if (url.endsWith('/api/settings') && (!init?.method || init.method === 'GET')) {
        return new Response(JSON.stringify(initial), { status: 200 })
      }
      if (url.endsWith('/api/settings') && init?.method === 'PUT') {
        const body = JSON.parse(String(init.body)) as typeof initial
        return new Response(JSON.stringify(body), { status: 200 })
      }
      return new Response('{}', { status: 404 })
    })

    const user = userEvent.setup()
    renderSettings()

    const masterToggle = await screen.findByLabelText(/Enable external lookups/i)
    const rdapToggle = screen.getByLabelText(/Enable RDAP/i)
    const sntpInput = screen.getByLabelText(/SNTP time server/i)

    expect(masterToggle).not.toBeChecked()
    await user.click(masterToggle)
    await user.click(rdapToggle)
    await user.type(sntpInput, 'pool.ntp.org')
    await user.click(screen.getByRole('button', { name: 'Save settings' }))

    await waitFor(() => expect(screen.getByText('Saved and applied.')).toBeInTheDocument())
    const putCall = fetchMock.mock.calls.find(
      ([u, init]) => String(u).endsWith('/api/settings') && init?.method === 'PUT',
    )
    expect(putCall).toBeDefined()
    const sent = JSON.parse(String(putCall?.[1]?.body)) as typeof initial
    expect(sent.external_lookups).toBe(true)
    expect(sent.rdap_lookups).toBe(true)
    expect(sent.sntp_server).toBe('pool.ntp.org')
  })
})
