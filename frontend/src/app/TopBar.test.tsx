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

function renderTopBar() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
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
})
