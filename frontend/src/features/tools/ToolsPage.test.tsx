import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError } from '@/services/api'

import { ToolsPage } from './ToolsPage'

const mocks = vi.hoisted(() => ({
  useLiveStatus: vi.fn(),
  useTargets: vi.fn(),
  fetchLookupStatus: vi.fn(),
  fetchToolRun: vi.fn(),
  startPortScan: vi.fn(),
  fetchDiagnosticJob: vi.fn(),
  fetchTraceRun: vi.fn(),
  startMtr: vi.fn(),
  startPmtud: vi.fn(),
  startTcpTiming: vi.fn(),
}))

vi.mock('@/features/live/useLiveStatus', () => ({
  useLiveStatus: mocks.useLiveStatus,
}))

vi.mock('@/features/targets/useTargets', () => ({
  useTargets: mocks.useTargets,
}))

vi.mock('@/services/tools', () => ({
  fetchLookupStatus: mocks.fetchLookupStatus,
  fetchToolRun: mocks.fetchToolRun,
  startPortScan: mocks.startPortScan,
  startBgpInfo: vi.fn(),
  startDnsLookup: vi.fn(),
  startDomainWhois: vi.fn(),
  startIpLookup: vi.fn(),
  startIpBlacklist: vi.fn(),
  startMacLookup: vi.fn(),
  startMxLookup: vi.fn(),
  startNslookup: vi.fn(),
  startPathping: vi.fn(),
  startPing: vi.fn(),
  startSntpLookup: vi.fn(),
  startTraceroute: vi.fn(),
  startWhatIsMyIp: vi.fn(),
}))

vi.mock('@/services/diagnostics', () => ({
  fetchDiagnosticJob: mocks.fetchDiagnosticJob,
  fetchTraceRun: mocks.fetchTraceRun,
  startMtr: mocks.startMtr,
  startPmtud: mocks.startPmtud,
  startTcpTiming: mocks.startTcpTiming,
}))

const portRun = {
  run_id: 'run-port-1',
  tool: 'port_scan' as const,
  status: 'finished' as const,
  events: [
    {
      type: 'tool' as const,
      run_id: 'run-port-1',
      tool: 'port_scan' as const,
      event: 'result' as const,
      address: '127.0.0.1',
      scope: 'loopback',
      scanned: 1,
      open: 1,
      closed: 0,
      filtered: 0,
      rows: [{ port: 59698, state: 'open' as const }],
    },
    {
      type: 'tool' as const,
      run_id: 'run-port-1',
      tool: 'port_scan' as const,
      event: 'finished' as const,
      ok: true,
    },
  ],
}

function renderToolsPage(entry = '/tools') {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })

  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter initialEntries={[entry]}>
        <Routes>
          <Route path="/tools" element={<ToolsPage />} />
          <Route path="/settings" element={<p>Settings</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('ToolsPage', () => {
  beforeEach(() => {
    sessionStorage.clear()
    mocks.useLiveStatus.mockReturnValue({ toolEvents: [], isConnected: true })
    mocks.useTargets.mockReturnValue({ data: [] })
    mocks.fetchLookupStatus.mockResolvedValue({
      external_lookups: false,
      sources: {},
      attribution: { oui: 'IEEE', geoip: 'GeoIP' },
      dns_record_types: ['ALL'],
    })
    mocks.fetchToolRun.mockResolvedValue(portRun)
    mocks.startPortScan.mockResolvedValue({ run_id: 'run-port-1' })
    mocks.fetchDiagnosticJob.mockReset()
    mocks.fetchTraceRun.mockReset()
    mocks.startMtr.mockReset()
    mocks.startPmtud.mockReset()
    mocks.startTcpTiming.mockReset()
  })

  it('runs a deep-linked port scan and restores its result after remount', async () => {
    const user = userEvent.setup()
    const firstRender = renderToolsPage('/tools?tool=port_scan&target=127.0.0.1&ports=59698')

    expect(screen.getByLabelText('Target')).toHaveValue('127.0.0.1')
    expect(screen.getByLabelText('Ports or preset')).toHaveValue('59698')

    await user.click(screen.getByRole('button', { name: 'Scan ports' }))

    expect(mocks.startPortScan).toHaveBeenCalledWith('127.0.0.1', '59698')
    expect(await screen.findByText('Scan complete')).toBeInTheDocument()
    expect(screen.getByText('open')).toBeInTheDocument()
    await waitFor(() => {
      expect(sessionStorage.getItem('pulsemonitor.tools.recentRuns.v1')).toContain('run-port-1')
    })

    firstRender.unmount()
    mocks.fetchToolRun.mockResolvedValue(portRun)
    renderToolsPage('/tools')

    expect(await screen.findByText('Scan complete')).toBeInTheDocument()
    expect(screen.getByText('open')).toBeInTheDocument()
    expect(mocks.fetchToolRun).toHaveBeenCalledWith('run-port-1')
  })

  it('filters the mobile tool switcher by category and search', async () => {
    const user = userEvent.setup()
    renderToolsPage()

    expect(screen.getByRole('link', { name: 'Open network utilities' })).toHaveAttribute(
      'href',
      '/network-utilities',
    )
    const mobileTools = screen.getByRole('group', { name: 'Mobile network tools' })
    expect(within(mobileTools).getByRole('button', { name: 'Ping' })).toBeInTheDocument()

    await user.selectOptions(screen.getByLabelText('Mobile tool category'), 'Time & Security')
    expect(within(mobileTools).getByRole('button', { name: 'SNTP time check' })).toBeInTheDocument()
    expect(within(mobileTools).queryByRole('button', { name: 'Ping' })).not.toBeInTheDocument()

    await user.type(screen.getByLabelText('Search network tools'), 'blacklist')
    expect(within(mobileTools).getByRole('button', { name: 'IP blacklist' })).toBeInTheDocument()
    expect(
      within(mobileTools).queryByRole('button', { name: 'Port scanner' }),
    ).not.toBeInTheDocument()
  })

  it('shows an explicit message when a restored run has expired', async () => {
    sessionStorage.setItem(
      'pulsemonitor.tools.recentRuns.v1',
      JSON.stringify([
        {
          id: 'expired-run',
          tool: 'port_scan',
          toolLabel: 'Port scanner',
          target: '127.0.0.1 (59698)',
          runId: 'expired-run',
        },
      ]),
    )
    mocks.fetchToolRun.mockRejectedValue(
      new ApiError(404, 'tool run is no longer available; start a new run'),
    )

    renderToolsPage('/tools')

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'This tool run is no longer available on the server. Start a new run.',
    )
    expect(screen.queryByText('Waiting for output…')).not.toBeInTheDocument()
  })

  it('surfaces and retries a failed diagnostic status request', async () => {
    const user = userEvent.setup()
    mocks.useTargets.mockReturnValue({
      data: [{ id: 1, name: 'loopback', host_or_ip: '127.0.0.1' }],
    })
    mocks.startMtr.mockResolvedValue({ job_id: 42, status: 'queued' })
    mocks.fetchDiagnosticJob
      .mockRejectedValueOnce(new ApiError(503, 'database temporarily unavailable'))
      .mockResolvedValueOnce({ id: 42, status: 'completed', tool_type: 'mtr' })

    renderToolsPage('/tools?tool=path_diagnostics')
    await user.selectOptions(screen.getByLabelText('Target'), '1')
    await user.click(screen.getByRole('button', { name: 'MTR' }))

    expect(
      await screen.findByText(
        /Could not retrieve diagnostic job status: database temporarily unavailable/,
      ),
    ).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Retry status' }))
    await waitFor(() => expect(mocks.fetchDiagnosticJob).toHaveBeenCalledTimes(2))
    expect(await screen.findByText('completed')).toBeInTheDocument()
  })
})
