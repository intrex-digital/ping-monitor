import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import type { ReactNode } from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { NetworkUtilitiesPage } from './NetworkUtilitiesPage'

const mocks = vi.hoisted(() => ({
  calculateIpam: vi.fn(),
  fetchAllocations: vi.fn(),
  fetchReservations: vi.fn(),
  useCreateTarget: vi.fn(),
}))

vi.mock('@/app/AppLayout', () => ({
  AppLayout: ({ children }: { children: ReactNode }) => <>{children}</>,
}))

vi.mock('@/features/targets/useTargets', () => ({
  useCreateTarget: mocks.useCreateTarget,
}))

vi.mock('@/services/phase6', () => ({
  calculateIpam: mocks.calculateIpam,
  checkMailHealth: vi.fn(),
  createReservation: vi.fn(),
  deleteReservation: vi.fn(),
  exportIpam: vi.fn(),
  fetchAllocations: mocks.fetchAllocations,
  fetchReservations: mocks.fetchReservations,
  importIpam: vi.fn(),
  runDiscovery: vi.fn(),
  wakeOnLan: vi.fn(),
}))

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <NetworkUtilitiesPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('NetworkUtilitiesPage', () => {
  beforeEach(() => {
    mocks.calculateIpam.mockReset()
    mocks.fetchAllocations.mockReset()
    mocks.fetchReservations.mockReset()
    mocks.fetchReservations.mockResolvedValue([])
    mocks.useCreateTarget.mockReset()
    mocks.useCreateTarget.mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      error: null,
    })
  })

  it('keeps the four operational utilities together on their own page', async () => {
    renderPage()

    expect(await screen.findByRole('heading', { name: 'Network utilities' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'IPAM quick tools' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Subnet discovery' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Wake-on-LAN' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Mail health' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Open network diagnostics' })).toHaveAttribute(
      'href',
      '/tools',
    )
    expect(screen.getByRole('link', { name: 'IP Address Management' })).toHaveAttribute(
      'href',
      '/ipam',
    )
  })

  it('runs the IPAM calculation and allocation queries for the entered subnet', async () => {
    const user = userEvent.setup()
    mocks.calculateIpam.mockResolvedValue({
      cidr: '192.168.1.0/24',
      network: '192.168.1.0',
      broadcast: '192.168.1.255',
      first_usable: '192.168.1.1',
      last_usable: '192.168.1.254',
      usable_count: 254,
      total_count: 256,
    })
    mocks.fetchAllocations.mockResolvedValue({
      reserved_addresses: [],
      free_addresses: [],
      conflicts: [],
      reservation_conflicts: [],
    })
    renderPage()

    await user.click(screen.getByRole('button', { name: 'Calculate' }))

    expect(mocks.calculateIpam).toHaveBeenCalledWith('192.168.1.0/24', expect.any(Object))
    expect(mocks.fetchAllocations).toHaveBeenCalledWith('192.168.1.0/24', expect.any(Object))
    expect(await screen.findByText(/Network 192\.168\.1\.0/)).toBeInTheDocument()
  })
})
