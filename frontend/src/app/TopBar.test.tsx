import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { AdminTopBar } from './TopBar'

const fetchMonitoringStatusMock = vi.hoisted(() => vi.fn())
const startMonitoringMock = vi.hoisted(() => vi.fn())
const stopMonitoringMock = vi.hoisted(() => vi.fn())
const useLiveConnectedMock = vi.hoisted(() => vi.fn())

vi.mock('@/services/monitoring', () => ({
  fetchMonitoringStatus: fetchMonitoringStatusMock,
  startMonitoring: startMonitoringMock,
  stopMonitoring: stopMonitoringMock,
}))
vi.mock('@/features/live/useLiveStatus', () => ({
  useLiveConnected: useLiveConnectedMock,
}))
vi.mock('@/features/auth/useSession', () => ({
  useSession: () => ({ data: { username: 'admin' }, isPending: false, isError: false }),
}))
vi.mock('@/services/auth', () => ({ logout: vi.fn() }))

function renderTopBar(initialEntry = '/console') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[initialEntry]}>
        <AdminTopBar />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('AdminTopBar', () => {
  beforeEach(() => {
    fetchMonitoringStatusMock.mockReset()
    startMonitoringMock.mockReset()
    stopMonitoringMock.mockReset()
    useLiveConnectedMock.mockReset()
    useLiveConnectedMock.mockReturnValue(true)
  })

  it('toggles the monitoring engine off and back on from the topbar button', async () => {
    fetchMonitoringStatusMock.mockResolvedValue({
      running: true,
      state: 'running',
      hosts: 2,
      last_error: null,
    })
    stopMonitoringMock.mockResolvedValue({
      running: false,
      state: 'stopped',
      hosts: 2,
      last_error: null,
    })
    startMonitoringMock.mockResolvedValue({
      running: true,
      state: 'running',
      hosts: 2,
      last_error: null,
    })

    renderTopBar()

    const toggle = await screen.findByRole('button', { name: 'Live' })
    expect(toggle).toHaveAttribute('aria-pressed', 'true')

    await userEvent.click(toggle)
    expect(stopMonitoringMock).toHaveBeenCalledTimes(1)

    const stoppedButton = await screen.findByRole('button', { name: 'Service Off' })
    expect(stoppedButton).toHaveAttribute('aria-pressed', 'false')

    await userEvent.click(stoppedButton)
    expect(startMonitoringMock).toHaveBeenCalledTimes(1)

    const restartedButton = await screen.findByRole('button', { name: 'Live' })
    expect(restartedButton).toHaveAttribute('aria-pressed', 'true')
  })

  it('shows Offline when WebSocket is disconnected while service is on', async () => {
    useLiveConnectedMock.mockReturnValue(false)
    fetchMonitoringStatusMock.mockResolvedValue({
      running: true,
      state: 'running',
      hosts: 1,
      last_error: null,
    })

    renderTopBar()

    const toggle = await screen.findByRole('button', { name: 'Offline' })
    expect(toggle).toHaveAttribute('aria-pressed', 'true')
  })

  it('shows a retry and disables service toggling when status cannot be loaded', async () => {
    fetchMonitoringStatusMock
      .mockRejectedValueOnce(new Error('service unavailable'))
      .mockResolvedValueOnce({
        running: true,
        state: 'running',
        hosts: 2,
        last_error: null,
      })

    renderTopBar()

    const retry = await screen.findByRole('button', { name: 'Retry status' })
    const statusButton = screen.getByRole('button', { name: 'Status unavailable' })
    expect(statusButton).toBeDisabled()

    await userEvent.click(retry)
    expect(await screen.findByRole('button', { name: 'Live' })).toBeEnabled()
  })

  it('organizes destinations into expandable groups and marks the current destination', async () => {
    fetchMonitoringStatusMock.mockResolvedValue({
      running: true,
      state: 'running',
      hosts: 1,
      last_error: null,
    })

    renderTopBar('/targets')

    const monitorMenu = screen.getByRole('button', { name: 'Monitor' })
    expect(monitorMenu).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByRole('link', { name: 'Targets' })).not.toBeInTheDocument()

    await userEvent.click(monitorMenu)

    expect(monitorMenu).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByRole('link', { name: 'Targets' })).toHaveAttribute('aria-current', 'page')
    expect(screen.getByRole('link', { name: 'Observability' })).toBeInTheDocument()
  })

  it('offers network utilities as a separate destination from the site manager', async () => {
    fetchMonitoringStatusMock.mockResolvedValue({
      running: true,
      state: 'running',
      hosts: 1,
      last_error: null,
    })

    renderTopBar()
    await userEvent.click(screen.getByRole('button', { name: 'Tools & help' }))

    expect(screen.getByRole('link', { name: 'Network utilities' })).toHaveAttribute(
      'href',
      '/network-utilities',
    )
  })

  it('closes the open group with Escape and keeps keyboard focus on its trigger', async () => {
    fetchMonitoringStatusMock.mockResolvedValue({
      running: true,
      state: 'running',
      hosts: 1,
      last_error: null,
    })

    renderTopBar()

    const manageMenu = screen.getByRole('button', { name: 'Manage' })
    await userEvent.click(manageMenu)
    expect(manageMenu).toHaveAttribute('aria-expanded', 'true')

    await userEvent.keyboard('{Escape}')

    expect(manageMenu).toHaveAttribute('aria-expanded', 'false')
    expect(manageMenu).toHaveFocus()
  })

  it('closes section navigation when a utility control is clicked', async () => {
    fetchMonitoringStatusMock.mockResolvedValue({
      running: true,
      state: 'running',
      hosts: 1,
      last_error: null,
    })

    renderTopBar()

    const monitorMenu = screen.getByRole('button', { name: 'Monitor' })
    await userEvent.click(monitorMenu)
    expect(monitorMenu).toHaveAttribute('aria-expanded', 'true')

    await userEvent.click(screen.getByRole('button', { name: 'Dark theme' }))

    expect(monitorMenu).toHaveAttribute('aria-expanded', 'false')
  })

  it('opens a grouped navigation panel for narrow layouts and closes after navigation', async () => {
    fetchMonitoringStatusMock.mockResolvedValue({
      running: true,
      state: 'running',
      hosts: 1,
      last_error: null,
    })

    renderTopBar()

    const mobileMenu = screen.getByRole('button', { name: 'Open navigation menu' })
    await userEvent.click(mobileMenu)

    expect(mobileMenu).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByRole('navigation', { name: 'Mobile navigation' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('link', { name: 'Settings' }))
    expect(screen.getByRole('button', { name: 'Open navigation menu' })).toHaveAttribute(
      'aria-expanded',
      'false',
    )
  })
})
