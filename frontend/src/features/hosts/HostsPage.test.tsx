import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError } from '@/services/api'
import type { Host } from '@/types/host'

import { HostsPage } from './HostsPage'

const fetchHostsMock = vi.hoisted(() => vi.fn())
const updateHostMock = vi.hoisted(() => vi.fn())
const createHostMock = vi.hoisted(() => vi.fn())
const deleteHostMock = vi.hoisted(() => vi.fn())
const resetHostMock = vi.hoisted(() => vi.fn())
const resetAllMock = vi.hoisted(() => vi.fn())
const useLiveStatusMock = vi.hoisted(() => vi.fn())

vi.mock('@/services/hosts', () => ({
  fetchHosts: fetchHostsMock,
  createHost: createHostMock,
  updateHost: updateHostMock,
  deleteHost: deleteHostMock,
  resetHostStats: resetHostMock,
  resetAllStats: resetAllMock,
  EXPORT_FILE_URL: '/api/hosts/export',
}))
vi.mock('@/features/live/useLiveStatus', () => ({
  useLiveStatus: useLiveStatusMock,
  useLiveConnected: () => true,
}))
vi.mock('@/services/monitoring', () => ({
  fetchSettings: vi.fn().mockResolvedValue({
    interval_seconds: 5,
    retry_seconds: 2,
    timeout_ms: 1000,
    failure_threshold: 3,
    warning_latency_ms: 150,
    warning_loss_percent: 2,
  }),
}))

function makeHost(overrides: Partial<Host> = {}): Host {
  return {
    id: 1,
    name: 'core-1',
    address: '10.0.0.1',
    group_name: 'core',
    notes: null,
    enabled: true,
    created_at: '2026-12-11T10:00:00Z',
    updated_at: '2026-12-11T10:00:00Z',
    ...overrides,
  }
}

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })

  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <HostsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('HostsPage', () => {
  beforeEach(() => {
    fetchHostsMock.mockReset()
    updateHostMock.mockReset()
    createHostMock.mockReset()
    deleteHostMock.mockReset()
    resetHostMock.mockReset()
    resetAllMock.mockReset()
    useLiveStatusMock.mockReset()

    fetchHostsMock.mockResolvedValue([
      makeHost(),
      makeHost({
        id: 2,
        name: 'edge-switch',
        address: '10.0.0.2',
        group_name: 'edge',
        enabled: false,
      }),
    ])
    deleteHostMock.mockResolvedValue(undefined)
    resetHostMock.mockResolvedValue(undefined)
    resetAllMock.mockResolvedValue(undefined)
    useLiveStatusMock.mockReturnValue({
      snapshot: {
        at: '2026-12-11T10:15:30Z',
        hosts: [
          { host_id: 1, state: 'up', rtt_ms: 4, failures: 0, sent: 7, received: 7 },
          { host_id: 2, state: 'paused', rtt_ms: null, failures: 0, sent: 0, received: 0 },
        ],
      },
      isConnected: true,
    })
  })

  it('lists the hosts with their live state and counters', async () => {
    renderPage()

    expect(await screen.findByText('core-1')).toBeInTheDocument()
    expect(screen.getByText('edge-switch')).toBeInTheDocument()

    const table = within(screen.getByRole('table'))
    expect(table.getByText('UP')).toBeInTheDocument()
    expect(table.getByText('PAUSED')).toBeInTheDocument()
    expect(table.getByText('4 ms')).toBeInTheDocument()
  })

  it('filters by description or host as the search term is typed', async () => {
    renderPage()
    await screen.findByText('core-1')

    await userEvent.type(screen.getByLabelText('Search by host or description'), '10.0.0.2')

    expect(screen.queryByText('core-1')).not.toBeInTheDocument()
    expect(screen.getByText('edge-switch')).toBeInTheDocument()
  })

  it('says when no host matches and offers to clear the search', async () => {
    renderPage()
    await screen.findByText('core-1')

    await userEvent.type(screen.getByLabelText('Search by host or description'), 'nothing-matches')

    expect(await screen.findByText(/No hosts match/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Clear search' }))
    expect(await screen.findByText('core-1')).toBeInTheDocument()
  })

  it('opens the edit form with the description and host filled in', async () => {
    renderPage()
    await screen.findByText('core-1')

    await userEvent.click(screen.getByRole('button', { name: 'Edit core-1' }))

    expect(screen.getByLabelText('Description')).toHaveValue('core-1')
    expect(screen.getByLabelText('Host')).toHaveValue('10.0.0.1')
  })

  it('adds a host through the form', async () => {
    createHostMock.mockResolvedValue(makeHost({ id: 3, name: 'new-host', address: '10.0.0.3' }))
    renderPage()
    await screen.findByText('core-1')

    await userEvent.click(screen.getByRole('button', { name: 'Add Host' }))
    await userEvent.type(screen.getByLabelText('Description'), 'new-host')
    await userEvent.type(screen.getByLabelText('Host'), '10.0.0.3')
    const dialog = screen.getByRole('dialog')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Add host' }))

    expect(createHostMock).toHaveBeenCalled()
  })

  it('shows the reason a host was refused', async () => {
    createHostMock.mockRejectedValue(new ApiError(409, '10.0.0.1 is already monitored as core-1'))
    renderPage()
    await screen.findByText('core-1')

    await userEvent.click(screen.getByRole('button', { name: 'Add Host' }))
    await userEvent.type(screen.getByLabelText('Description'), 'duplicate')
    await userEvent.type(screen.getByLabelText('Host'), '10.0.0.1')
    const form = screen.getByRole('dialog')
    await userEvent.click(within(form).getByRole('button', { name: 'Add host' }))

    expect(await screen.findByText('10.0.0.1 is already monitored as core-1')).toBeInTheDocument()
  })

  it('deletes a host after confirmation', async () => {
    renderPage()
    await screen.findByText('core-1')

    await userEvent.click(screen.getByRole('button', { name: 'Delete core-1' }))
    await userEvent.click(screen.getByRole('button', { name: 'Delete host' }))

    expect(deleteHostMock.mock.calls[0]?.[0]).toBe(1)
  })

  it('resets all statistics after confirmation', async () => {
    renderPage()
    await screen.findByText('core-1')

    await userEvent.click(screen.getByRole('button', { name: 'Reset All Ping Stats' }))
    await userEvent.click(screen.getByRole('button', { name: 'Reset everything' }))

    expect(resetAllMock).toHaveBeenCalled()
  })

  it('explains an empty list and offers the next step', async () => {
    fetchHostsMock.mockResolvedValue([])
    renderPage()

    expect(await screen.findByText('No hosts yet. Add one, or import a list.')).toBeInTheDocument()
  })

  it('offers a retry when the list cannot be loaded', async () => {
    fetchHostsMock.mockRejectedValue(new ApiError(500, 'boom'))
    renderPage()

    expect(await screen.findByText('Could not load the hosts.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Retry' })).toBeInTheDocument()
  })
})
