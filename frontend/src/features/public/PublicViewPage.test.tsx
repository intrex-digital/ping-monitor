import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { PublicViewPage } from './PublicViewPage'

const fetchPublicStatusMock = vi.hoisted(() => vi.fn())

vi.mock('@/services/publicStatus', () => ({ fetchPublicStatus: fetchPublicStatusMock }))

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <PublicViewPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('PublicViewPage', () => {
  beforeEach(() => {
    fetchPublicStatusMock.mockReset()
    fetchPublicStatusMock.mockResolvedValue({
      at: '2026-12-12T10:30:00Z',
      hosts: [
        {
          id: 1,
          description: 'Google DNS',
          host: '8.8.8.8',
          state: 'up',
          rtt_ms: 12,
          loss_percent: 0,
          state_since: '2026-12-12T10:29:00Z',
        },
        {
          id: 2,
          description: 'Edge router',
          host: '10.0.0.1',
          state: 'down',
          rtt_ms: null,
          loss_percent: 100,
          state_since: '2026-12-12T10:28:00Z',
        },
      ],
    })
  })

  it('shows the hosts read-only, with no management buttons', async () => {
    renderPage()

    expect((await screen.findAllByText('Google DNS')).length).toBeGreaterThan(0)
    expect(screen.getAllByText('Edge router').length).toBeGreaterThan(0)
    expect(screen.getAllByText('UP').length).toBeGreaterThan(0)
    expect(screen.getAllByText('DOWN').length).toBeGreaterThan(0)
    expect(screen.getAllByText('12 ms').length).toBeGreaterThan(0)

    expect(screen.queryByRole('button', { name: /Delete/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Reset/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Edit/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Add Host' })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Go to Console' })).toBeInTheDocument()
  })

  it('says so when no hosts have been added', async () => {
    fetchPublicStatusMock.mockResolvedValue({ at: '2026-12-12T10:30:00Z', hosts: [] })
    renderPage()

    expect(await screen.findByText('No hosts have been added yet.')).toBeInTheDocument()
  })
})
