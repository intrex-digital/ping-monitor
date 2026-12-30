import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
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
      sites: [{ id: 1, name: 'Public site', parent_site_id: null }],
      groups: [
        {
          id: 10,
          name: 'Public devices',
          parent_group_id: null,
          site_id: 1,
        },
      ],
      targets: [{ id: 100, name: 'Public router', status: 'up', latency_ms: 42 }],
      memberships: [{ target_id: 100, group_id: 10 }],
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

  it('shows the site hierarchy without the legacy hosts table', async () => {
    renderPage()

    expect(await screen.findByText('Public site')).toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
    expect(screen.queryByText('Google DNS')).not.toBeInTheDocument()
    expect(screen.queryByText('Edge router')).not.toBeInTheDocument()
  })

  it('shows an empty state when no sites are configured', async () => {
    fetchPublicStatusMock.mockResolvedValue({
      at: '2026-12-12T10:30:00Z',
      hosts: [],
      sites: [],
      groups: [],
      targets: [],
      memberships: [],
    })
    renderPage()

    expect(
      await screen.findByText('No sites have been configured for public monitoring.'),
    ).toBeInTheDocument()
  })

  it('shows a selectable public site tree without target addresses', async () => {
    const user = userEvent.setup()
    renderPage()

    expect(await screen.findByText('Public site')).toBeInTheDocument()
    await user.selectOptions(screen.getByRole('combobox', { name: 'Select site to view' }), '1')
    await user.click(screen.getByRole('button', { name: 'Tree view' }))

    expect(screen.getByText('Public devices')).toBeInTheDocument()
    expect(screen.getByText('Public router')).toBeInTheDocument()
    expect(screen.getByText('42 ms')).toBeInTheDocument()
    expect(screen.queryByText('192.0.2.100')).not.toBeInTheDocument()
    expect(screen.getByRole('combobox', { name: 'Select site to view' })).toHaveValue('1')
  })
})
