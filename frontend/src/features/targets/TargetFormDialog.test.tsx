import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { TargetFormDialog } from './TargetFormDialog'

const fetchHostsMock = vi.hoisted(() => vi.fn())
const fetchTargetsMock = vi.hoisted(() => vi.fn())
const createTargetMock = vi.hoisted(() => vi.fn())

vi.mock('@/services/hosts', () => ({
  fetchHosts: fetchHostsMock,
  createHost: vi.fn(),
  updateHost: vi.fn(),
  deleteHost: vi.fn(),
  resetHostStats: vi.fn(),
  resetAllStats: vi.fn(),
}))

vi.mock('@/services/targets', () => ({
  fetchTargets: fetchTargetsMock,
  createTarget: createTargetMock,
  updateTarget: vi.fn(),
  deleteTarget: vi.fn(),
  fetchTargetSamples: vi.fn(),
  fetchTargetSeries: vi.fn(),
}))

describe('TargetFormDialog', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    fetchHostsMock.mockResolvedValue([
      {
        id: 1,
        name: 'Core Router',
        address: '10.0.0.1',
        group_name: 'HQ',
        notes: null,
        enabled: true,
        created_at: '2026-12-20T10:00:00Z',
        updated_at: '2026-12-20T10:00:00Z',
      },
      {
        id: 2,
        name: 'Edge Switch',
        address: '10.0.0.2',
        group_name: 'Branch',
        notes: null,
        enabled: true,
        created_at: '2026-12-20T10:00:00Z',
        updated_at: '2026-12-20T10:00:00Z',
      },
    ])
    fetchTargetsMock.mockResolvedValue([])
    createTargetMock.mockResolvedValue({ id: 99 })
  })

  it('fills description, host, and site when selecting a single Console host', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const onClose = vi.fn()

    render(
      <QueryClientProvider client={client}>
        <TargetFormDialog target={null} onClose={onClose} />
      </QueryClientProvider>,
    )

    const trigger = screen.getByRole('button', {
      name: /Pick from Console device list/i,
    })
    await userEvent.click(trigger)

    const coreCheckbox = await screen.findByRole('checkbox', { name: /Core Router/i })
    await userEvent.click(coreCheckbox)

    expect(screen.getByLabelText('Description')).toHaveValue('Core Router')
    expect(screen.getByLabelText('Host or IP')).toHaveValue('10.0.0.1')
    expect(screen.getByLabelText('Site')).toHaveValue('HQ')

    await userEvent.click(screen.getByRole('button', { name: 'Add target' }))

    expect(createTargetMock).toHaveBeenCalledTimes(1)
    expect(createTargetMock.mock.calls[0]?.[0]).toEqual(
      expect.objectContaining({
        name: 'Core Router',
        host_or_ip: '10.0.0.1',
        site: 'HQ',
      }),
    )
    expect(onClose).toHaveBeenCalled()
  })

  it('allows selecting multiple Console devices and creating targets for all of them', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    const onClose = vi.fn()

    render(
      <QueryClientProvider client={client}>
        <TargetFormDialog target={null} onClose={onClose} />
      </QueryClientProvider>,
    )

    await userEvent.click(
      screen.getByRole('button', { name: /Pick from Console device list/i }),
    )

    await userEvent.click(await screen.findByRole('checkbox', { name: /Core Router/i }))
    await userEvent.click(screen.getByRole('checkbox', { name: /Edge Switch/i }))

    expect(screen.getByText(/2 Console devices selected/i)).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Add 2 targets' }))

    expect(createTargetMock).toHaveBeenCalledTimes(2)
    expect(createTargetMock.mock.calls[0]?.[0]).toEqual(
      expect.objectContaining({
        name: 'Core Router',
        host_or_ip: '10.0.0.1',
        site: 'HQ',
      }),
    )
    expect(createTargetMock.mock.calls[1]?.[0]).toEqual(
      expect.objectContaining({
        name: 'Edge Switch',
        host_or_ip: '10.0.0.2',
        site: 'Branch',
      }),
    )
    expect(onClose).toHaveBeenCalled()
  })
})
