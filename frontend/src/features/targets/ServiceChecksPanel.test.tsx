import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { ServiceChecksPanel } from './ServiceChecksPanel'

const fetchChecksMock = vi.hoisted(() => vi.fn())
const createCheckMock = vi.hoisted(() => vi.fn())

vi.mock('@/services/serviceChecks', () => ({
  fetchServiceChecks: fetchChecksMock,
  fetchServiceCheckResults: vi.fn().mockResolvedValue([]),
  fetchServiceCheckRollups: vi.fn().mockResolvedValue([]),
  createServiceCheck: createCheckMock,
  updateServiceCheck: vi.fn(),
  deleteServiceCheck: vi.fn(),
  runServiceCheck: vi.fn(),
}))

describe('ServiceChecksPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    fetchChecksMock.mockResolvedValue([])
    createCheckMock.mockResolvedValue({ id: 12 })
  })

  it('creates a service check from the per-target form', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={client}>
        <ServiceChecksPanel targetId={8} host="10.0.0.8" />
      </QueryClientProvider>,
    )

    await userEvent.type(screen.getByLabelText('Name'), 'Web service')
    await userEvent.click(screen.getByRole('button', { name: 'Add check' }))

    expect(createCheckMock).toHaveBeenCalledWith(
      expect.objectContaining({
        target_id: 8,
        name: 'Web service',
        kind: 'http',
        config: expect.objectContaining({ url: 'https://10.0.0.8/' }),
        interval_seconds: 300,
      }),
    )
  })

  it('rejects malformed configuration without making an API request', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={client}>
        <ServiceChecksPanel targetId={8} host="10.0.0.8" />
      </QueryClientProvider>,
    )

    await userEvent.type(screen.getByLabelText('Name'), 'Web service')
    await userEvent.clear(screen.getByLabelText('Service check configuration'))
    fireEvent.change(screen.getByLabelText('Service check configuration'), {
      target: { value: '{invalid' },
    })
    await userEvent.click(screen.getByRole('button', { name: 'Add check' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Configuration must be valid JSON.')
    expect(createCheckMock).not.toHaveBeenCalled()
  })
})
