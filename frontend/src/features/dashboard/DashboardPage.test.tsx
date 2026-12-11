import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { Host } from '@/types/host'
import type { Snapshot } from '@/types/monitoring'

import { DashboardPage } from './DashboardPage'

const fetchHostsMock = vi.hoisted(() => vi.fn())
const fetchSettingsMock = vi.hoisted(() => vi.fn())
const useLiveStatusMock = vi.hoisted(() => vi.fn())

vi.mock('@/services/hosts', () => ({ fetchHosts: fetchHostsMock }))
vi.mock('@/services/monitoring', () => ({ fetchSettings: fetchSettingsMock }))
vi.mock('@/features/live/useLiveStatus', () => ({
  useLiveStatus: useLiveStatusMock,
  // The layout shows the connection indicator; the dashboard test is not about it.
  useLiveConnected: () => true,
}))
vi.mock('@/services/auth', () => ({ fetchSession: vi.fn(), login: vi.fn(), logout: vi.fn() }))

const HOSTS: Host[] = [
  {
    id: 1,
    name: 'core-1',
    address: '10.0.0.1',
    group_name: null,
    notes: null,
    enabled: true,
    created_at: '2026-12-11T10:00:00Z',
    updated_at: '2026-12-11T10:00:00Z',
  },
  {
    id: 2,
    name: 'edge-switch',
    address: '10.0.0.2',
    group_name: null,
    notes: null,
    enabled: true,
    created_at: '2026-12-11T10:00:00Z',
    updated_at: '2026-12-11T10:00:00Z',
  },
  {
    id: 3,
    name: 'paused-host',
    address: '10.0.0.3',
    group_name: null,
    notes: null,
    enabled: false,
    created_at: '2026-12-11T10:00:00Z',
    updated_at: '2026-12-11T10:00:00Z',
  },
]

const SNAPSHOT: Snapshot = {
  at: '2026-12-11T10:15:30Z',
  hosts: [
    { host_id: 1, state: 'up', rtt_ms: 12, failures: 0 },
    { host_id: 2, state: 'down', rtt_ms: null, failures: 3 },
  ],
}

function renderDashboard() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })

  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('DashboardPage', () => {
  beforeEach(() => {
    fetchHostsMock.mockReset()
    fetchSettingsMock.mockReset()
    useLiveStatusMock.mockReset()

    fetchHostsMock.mockResolvedValue(HOSTS)
    fetchSettingsMock.mockResolvedValue({
      interval_seconds: 5,
      retry_seconds: 2,
      timeout_ms: 1000,
      failure_threshold: 3,
      warning_latency_ms: 150,
      warning_loss_percent: 2,
    })
    useLiveStatusMock.mockReturnValue({ snapshot: SNAPSHOT, isConnected: true })
  })

  it('counts the hosts by state once the snapshot arrives', async () => {
    renderDashboard()

    expect(await screen.findByText('core-1')).toBeInTheDocument()

    const cards = within(screen.getByRole('main'))
    expect(cards.getByText('Total')).toBeInTheDocument()
    // Up one, Down one, Paused one: the two enabled hosts are in the snapshot.
    expect(screen.getByText('3')).toBeInTheDocument()
  })

  it('shows the state and latency of each host', async () => {
    renderDashboard()
    await screen.findByText('core-1')

    const table = within(screen.getByRole('table'))
    expect(table.getByText('Up')).toBeInTheDocument()
    expect(table.getByText('Down')).toBeInTheDocument()
    expect(table.getByText('Paused')).toBeInTheDocument()
    expect(table.getByText('12 ms')).toBeInTheDocument()
    expect(table.getAllByText('—')).toHaveLength(2)
  })

  it('marks a slow host as a warning rather than up', async () => {
    useLiveStatusMock.mockReturnValue({
      snapshot: {
        at: SNAPSHOT.at,
        hosts: [{ host_id: 1, state: 'up', rtt_ms: 400, failures: 0 }],
      },
      isConnected: true,
    })
    renderDashboard()
    await screen.findByText('core-1')

    const table = within(screen.getByRole('table'))
    expect(table.getByText('Warning')).toBeInTheDocument()
  })

  it('warns when an up host is dropping packets', async () => {
    // DESIGN.md: a warning is high latency or loss, not latency only.
    useLiveStatusMock.mockReturnValue({
      snapshot: {
        at: SNAPSHOT.at,
        hosts: [{ host_id: 1, state: 'up', rtt_ms: 10, failures: 0, loss_percent: 8 }],
      },
      isConnected: true,
    })
    renderDashboard()
    await screen.findByText('core-1')

    const table = within(screen.getByRole('table'))
    expect(table.getByText('Warning')).toBeInTheDocument()
  })

  it('filters the table by selecting a card', async () => {
    renderDashboard()
    await screen.findByText('core-1')

    await userEvent.click(screen.getByRole('button', { name: /Down/ }))

    const table = within(screen.getByRole('table'))
    expect(table.getByText('edge-switch')).toBeInTheDocument()
    expect(table.queryByText('core-1')).not.toBeInTheDocument()
  })

  it('says the data is old when the connection drops', async () => {
    useLiveStatusMock.mockReturnValue({ snapshot: SNAPSHOT, isConnected: false })
    renderDashboard()

    expect(await screen.findByText(/Connection lost\. Showing data from/)).toBeInTheDocument()
  })

  it('explains an empty dashboard', async () => {
    fetchHostsMock.mockResolvedValue([])
    renderDashboard()

    expect(await screen.findByText('No hosts yet. Add one, or import a list.')).toBeInTheDocument()
  })
})
