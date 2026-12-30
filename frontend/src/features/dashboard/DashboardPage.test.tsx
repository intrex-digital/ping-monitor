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
const resetHostMock = vi.hoisted(() => vi.fn())
const resetAllMock = vi.hoisted(() => vi.fn())
const deleteHostMock = vi.hoisted(() => vi.fn())
const createHostMock = vi.hoisted(() => vi.fn())
const updateHostMock = vi.hoisted(() => vi.fn())

vi.mock('@/services/hosts', () => ({
  fetchHosts: fetchHostsMock,
  createHost: createHostMock,
  updateHost: updateHostMock,
  deleteHost: deleteHostMock,
  resetHostStats: resetHostMock,
  resetAllStats: resetAllMock,
  EXPORT_FILE_URL: '/api/hosts/export',
}))
vi.mock('@/services/monitoring', () => ({
  fetchSettings: fetchSettingsMock,
  fetchMonitoringStatus: vi
    .fn()
    .mockResolvedValue({ running: true, state: 'running', hosts: 0, last_error: null }),
  startMonitoring: vi.fn(),
  stopMonitoring: vi.fn(),
}))
vi.mock('@/features/live/useLiveStatus', () => ({
  useLiveStatus: useLiveStatusMock,
  // The layout shows the connection indicator; the dashboard test is not about it.
  useLiveConnected: () => true,
}))
vi.mock('@/services/auth', () => ({ fetchSession: vi.fn(), login: vi.fn(), logout: vi.fn() }))

const HOSTS: Host[] = [
  {
    id: 1,
    name: 'Google DNS',
    address: '8.8.8.8',
    group_name: null,
    notes: null,
    enabled: true,
    created_at: '2026-12-11T10:00:00Z',
    updated_at: '2026-12-11T10:00:00Z',
    target_id: null,
    subnet: null,
    tags_json: {},
    protocol: 'icmp',
    port: null,
    interval_ms: 5000,
    timeout_ms: 1000,
    payload_bytes: 56,
    df_flag: false,
    dscp: 0,
    dns_check_enabled: false,
    auto_trace_profile: 'default',
    alert_overrides_json: {},
    state: null,
    loss_10m: null,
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
    target_id: null,
    subnet: null,
    tags_json: {},
    protocol: 'icmp',
    port: null,
    interval_ms: 5000,
    timeout_ms: 1000,
    payload_bytes: 56,
    df_flag: false,
    dscp: 0,
    dns_check_enabled: false,
    auto_trace_profile: 'default',
    alert_overrides_json: {},
    state: null,
    loss_10m: null,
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
    target_id: null,
    subnet: null,
    tags_json: {},
    protocol: 'icmp',
    port: null,
    interval_ms: 5000,
    timeout_ms: 1000,
    payload_bytes: 56,
    df_flag: false,
    dscp: 0,
    dns_check_enabled: false,
    auto_trace_profile: 'default',
    alert_overrides_json: {},
    state: null,
    loss_10m: null,
  },
]

const SNAPSHOT: Snapshot = {
  at: '2026-12-11T10:15:30Z',
  hosts: [
    {
      host_id: 1,
      state: 'up',
      rtt_ms: 12,
      failures: 0,
      state_since: '2026-12-11T10:15:00Z',
      sent: 14,
      received: 14,
      sent_10m: 14,
      received_10m: 14,
      loss_10m: 0,
    },
    {
      host_id: 2,
      state: 'down',
      rtt_ms: null,
      failures: 3,
      state_since: '2026-12-11T10:15:20Z',
      sent: 4,
      received: 3,
      sent_10m: 4,
      received_10m: 3,
      loss_10m: 25,
    },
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
    resetHostMock.mockReset()
    resetAllMock.mockReset()
    deleteHostMock.mockReset()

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
    resetHostMock.mockResolvedValue(undefined)
    resetAllMock.mockResolvedValue(undefined)
    deleteHostMock.mockResolvedValue(undefined)
  })

  it('shows the numbered grid with description, host, status and counters', async () => {
    renderDashboard()

    expect(await screen.findByText('Google DNS')).toBeInTheDocument()
    expect(screen.getByText('8.8.8.8')).toBeInTheDocument()

    const table = within(screen.getByRole('table'))
    for (const heading of [
      '#',
      'Description',
      'Host',
      'Status',
      'Latency',
      'Sent',
      'Received',
      'Loss %',
      'Last 10M Sent',
      'Last 10M Received',
      'Status Duration',
      'Time',
      'Action',
    ]) {
      expect(table.getByRole('columnheader', { name: heading })).toBeInTheDocument()
    }

    expect(table.getByText('UP')).toBeInTheDocument()
    expect(table.getByText('DOWN')).toBeInTheDocument()
    expect(table.getByText('12 ms')).toBeInTheDocument()
    expect(table.getAllByText('14').length).toBeGreaterThan(0)
    expect(table.getByText('00:00:30')).toBeInTheDocument()
    expect(table.getByRole('link', { name: 'Run diagnostics for Google DNS' })).toBeInTheDocument()
    expect(table.getByRole('button', { name: 'Edit Google DNS' })).toBeInTheDocument()
    expect(table.queryByText('Tools', { exact: true })).not.toBeInTheDocument()
    expect(table.queryByText('Edit', { exact: true })).not.toBeInTheDocument()
    expect(table.queryByText('Delete', { exact: true })).not.toBeInTheDocument()
    expect(table.queryByText('Reset', { exact: true })).not.toBeInTheDocument()
  })

  it('marks a slow host with the warning state but keeps the UP word', async () => {
    useLiveStatusMock.mockReturnValue({
      snapshot: {
        at: SNAPSHOT.at,
        hosts: [{ host_id: 1, state: 'up', rtt_ms: 400, failures: 0 }],
      },
      isConnected: true,
    })
    renderDashboard()
    await screen.findByText('Google DNS')

    expect(screen.getByTitle('Replying, but slow or dropping packets')).toBeInTheDocument()
    expect(screen.getAllByText('UP').length).toBeGreaterThan(0)
  })

  it('filters by description or host as the user types', async () => {
    renderDashboard()
    await screen.findByText('Google DNS')

    await userEvent.type(screen.getByLabelText('Search by host or description'), '8.8')

    expect(screen.queryByText('edge-switch')).not.toBeInTheDocument()
    expect(screen.getByText('Google DNS')).toBeInTheDocument()
  })

  it('resets one host after confirmation', async () => {
    renderDashboard()
    await screen.findByText('Google DNS')

    await userEvent.click(screen.getByRole('button', { name: 'Reset Google DNS' }))
    await userEvent.click(screen.getByRole('button', { name: 'Reset statistics' }))

    expect(resetHostMock.mock.calls[0]?.[0]).toBe(1)
  })

  it('resets all statistics after confirmation', async () => {
    renderDashboard()
    await screen.findByText('Google DNS')

    await userEvent.click(screen.getByRole('button', { name: 'Reset All Ping Stats' }))
    await userEvent.click(screen.getByRole('button', { name: 'Reset everything' }))

    expect(resetAllMock).toHaveBeenCalled()
  })

  it('deletes a host after confirmation', async () => {
    renderDashboard()
    await screen.findByText('Google DNS')

    await userEvent.click(screen.getByRole('button', { name: 'Delete Google DNS' }))
    await userEvent.click(screen.getByRole('button', { name: 'Delete host' }))

    expect(deleteHostMock.mock.calls[0]?.[0]).toBe(1)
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

  it('allows adding multiple devices at once via Add more in the Add host dialog', async () => {
    createHostMock.mockResolvedValue({
      id: 10,
      name: 'Device A',
      address: '10.0.0.10',
      group_name: null,
      notes: null,
      enabled: true,
      created_at: '2026-12-20T10:00:00Z',
      updated_at: '2026-12-20T10:00:00Z',
    })
    renderDashboard()
    await screen.findByText('Google DNS')

    await userEvent.click(screen.getByRole('button', { name: /Add host/i }))
    await userEvent.click(screen.getByRole('button', { name: /Add more/i }))

    const descInputs = screen.getAllByLabelText('Description')
    const hostInputs = screen.getAllByLabelText('Host')
    expect(descInputs).toHaveLength(2)

    await userEvent.type(descInputs[0]!, 'Device A')
    await userEvent.type(hostInputs[0]!, '10.0.0.10')
    await userEvent.type(descInputs[1]!, 'Device B')
    await userEvent.type(hostInputs[1]!, '10.0.0.11')

    await userEvent.click(screen.getByRole('button', { name: 'Add 2 hosts' }))

    expect(createHostMock).toHaveBeenCalledTimes(2)
    expect(createHostMock.mock.calls[0]?.[0]).toEqual({
      name: 'Device A',
      address: '10.0.0.10',
      group_name: null,
      notes: null,
      protocol: 'icmp',
      port: null,
      interval_ms: 5000,
      timeout_ms: 1000,
      payload_bytes: 56,
      df_flag: false,
      dscp: 0,
      dns_check_enabled: false,
      subnet: null,
      tags_json: {},
      auto_trace_profile: 'default',
      alert_overrides_json: {},
    })
    expect(createHostMock.mock.calls[1]?.[0]).toEqual({
      name: 'Device B',
      address: '10.0.0.11',
      group_name: null,
      notes: null,
      protocol: 'icmp',
      port: null,
      interval_ms: 5000,
      timeout_ms: 1000,
      payload_bytes: 56,
      df_flag: false,
      dscp: 0,
      dns_check_enabled: false,
      subnet: null,
      tags_json: {},
      auto_trace_profile: 'default',
      alert_overrides_json: {},
    })
  })
})
