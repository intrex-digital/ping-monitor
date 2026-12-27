import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { AlertManagement } from '@/features/alerts/AlertManagement'

afterEach(() => {
  vi.restoreAllMocks()
})

describe('AlertManagement', () => {
  it('creates an alert rule through the authenticated API service', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = typeof input === 'string' ? input : input.toString()
      if (
        url === '/api/targets' ||
        (url === '/api/alerts/rules' && (!init?.method || init.method === 'GET')) ||
        url === '/api/alerts/maintenance'
      ) {
        return Response.json([])
      }
      if (url === '/api/operational') {
        return Response.json({ probe: {}, retention: {} })
      }
      if (url === '/api/alerts/rules' && init?.method === 'POST') {
        return Response.json({ id: 1, ...JSON.parse(String(init.body)) }, { status: 201 })
      }
      return Response.json({ detail: 'unexpected request' }, { status: 404 })
    })
    const queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
    })
    const user = userEvent.setup()

    render(
      <QueryClientProvider client={queryClient}>
        <AlertManagement />
      </QueryClientProvider>,
    )

    await user.type(screen.getByLabelText('Rule name'), 'WAN packet loss')
    await user.click(screen.getByRole('button', { name: 'Create rule' }))

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledWith(
        '/api/alerts/rules',
        expect.objectContaining({
          method: 'POST',
          body: expect.stringContaining('"name":"WAN packet loss"'),
        }),
      )
    })
  })
})
