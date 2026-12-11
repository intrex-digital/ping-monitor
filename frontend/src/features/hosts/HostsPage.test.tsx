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

vi.mock('@/services/hosts', () => ({
  fetchHosts: fetchHostsMock,
  createHost: createHostMock,
  updateHost: updateHostMock,
  deleteHost: deleteHostMock,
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
  })

  it('lists the hosts with their state', async () => {
    renderPage()

    expect(await screen.findByText('core-1')).toBeInTheDocument()
    expect(screen.getByText('edge-switch')).toBeInTheDocument()

    // The filter buttons use the same words, so the states are read from the table itself.
    const table = within(screen.getByRole('table'))
    expect(table.getByText('Watching')).toBeInTheDocument()
    expect(table.getByText('Paused')).toBeInTheDocument()
  })

  it('filters the list as the search term is typed', async () => {
    renderPage()
    await screen.findByText('core-1')

    await userEvent.type(screen.getByLabelText('Search hosts'), 'edge')

    expect(screen.queryByText('core-1')).not.toBeInTheDocument()
    expect(screen.getByText('edge-switch')).toBeInTheDocument()
  })

  it('filters by state', async () => {
    renderPage()
    await screen.findByText('core-1')

    await userEvent.click(screen.getByRole('button', { name: 'Paused' }))

    expect(await screen.findByText('edge-switch')).toBeInTheDocument()
    expect(screen.queryByText('core-1')).not.toBeInTheDocument()
  })

  it('says when no host matches and offers to clear the filters', async () => {
    renderPage()
    await screen.findByText('core-1')

    await userEvent.type(screen.getByLabelText('Search hosts'), 'nothing-matches')

    expect(await screen.findByText('No hosts match.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Clear filters' }))
    expect(await screen.findByText('core-1')).toBeInTheDocument()
  })

  it('pauses a host', async () => {
    updateHostMock.mockResolvedValue(makeHost({ enabled: false }))
    renderPage()
    await screen.findByText('core-1')

    const row = screen.getByText('core-1').closest('tr')
    await userEvent.click(within(row as HTMLElement).getByRole('button', { name: 'Pause' }))

    expect(updateHostMock).toHaveBeenCalledWith(1, { enabled: false })
  })

  it('adds a host through the form', async () => {
    createHostMock.mockResolvedValue(makeHost({ id: 3, name: 'new-host', address: '10.0.0.3' }))
    renderPage()
    await screen.findByText('core-1')

    await userEvent.click(screen.getByRole('button', { name: 'Add host' }))
    await userEvent.type(screen.getByLabelText('Name'), 'new-host')
    await userEvent.type(screen.getByLabelText('Address'), '10.0.0.3')
    const dialog = screen.getByRole('dialog')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Add host' }))

    expect(createHostMock).toHaveBeenCalled()
  })

  it('shows the reason a host was refused', async () => {
    createHostMock.mockRejectedValue(new ApiError(409, '10.0.0.1 is already monitored as core-1'))
    renderPage()
    await screen.findByText('core-1')

    await userEvent.click(screen.getByRole('button', { name: 'Add host' }))
    await userEvent.type(screen.getByLabelText('Name'), 'duplicate')
    await userEvent.type(screen.getByLabelText('Address'), '10.0.0.1')
    const form = screen.getByRole('dialog')
    await userEvent.click(within(form).getByRole('button', { name: 'Add host' }))

    expect(await screen.findByText('10.0.0.1 is already monitored as core-1')).toBeInTheDocument()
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
