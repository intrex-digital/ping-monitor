import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { AlertChannelSettings } from './AlertChannelSettings'

function renderSettings() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <AlertChannelSettings />
    </QueryClientProvider>,
  )
}

describe('AlertChannelSettings', () => {
  it('saves provider credentials without expecting them back from the API', async () => {
    const saved: Array<{ url: string; init?: RequestInit }> = []
    let channelList: object[] = []
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : input.toString()
      if (url.endsWith('/api/alerts/channels') && !init?.method) {
        return Response.json(channelList)
      }
      if (url.endsWith('/api/alerts/delivery-health')) {
        return Response.json({
          counts: { pending: 2 },
          latest_sent_at: null,
          oldest_pending_at: null,
        })
      }
      if (url.endsWith('/api/alerts/channels/email') && init?.method === 'PUT') {
        saved.push({ url, init })
        const channel = {
          id: 1,
          name: 'Primary email',
          route: 'email',
          provider: 'smtp',
          enabled: true,
          configured: true,
          quiet_start: null,
          quiet_end: null,
          timezone: 'UTC',
        }
        channelList = [channel]
        return Response.json(channel)
      }
      return new Response(null, { status: 404 })
    })

    const user = userEvent.setup()
    renderSettings()

    await user.clear(screen.getByLabelText('Channel name'))
    await user.type(screen.getByLabelText('Channel name'), 'Primary email')
    fireEvent.change(screen.getByLabelText('Provider configuration (JSON)'), {
      target: {
        value:
          '{"host":"smtp.example.com","sender":"monitor@example.com","recipient":"ops@example.com"}',
      },
    })
    await user.click(screen.getByRole('button', { name: 'Save channel' }))

    expect(await screen.findByRole('status')).toHaveTextContent('Channel saved.')
    expect(screen.getByText('Queued: 2')).toBeInTheDocument()
    const request = saved[0]
    expect(request).toBeDefined()
    const body = JSON.parse(String(request?.init?.body)) as {
      config: { host: string }
      name: string
    }
    expect(body.name).toBe('Primary email')
    expect(body.config.host).toBe('smtp.example.com')
    expect(fetchMock).toHaveBeenCalled()
    expect(await screen.findByText('Primary email')).toBeInTheDocument()
  })
})
