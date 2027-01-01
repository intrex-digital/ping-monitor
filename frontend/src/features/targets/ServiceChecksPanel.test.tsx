import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { ServiceChecksPanel } from './ServiceChecksPanel'

const fetchChecksMock = vi.hoisted(() => vi.fn())
const createCheckMock = vi.hoisted(() => vi.fn())
const deleteCheckMock = vi.hoisted(() => vi.fn())

vi.mock('@/services/serviceChecks', () => ({
  fetchServiceChecks: fetchChecksMock,
  fetchServiceCheckResults: vi.fn().mockResolvedValue([]),
  fetchServiceCheckRollups: vi.fn().mockResolvedValue([]),
  createServiceCheck: createCheckMock,
  updateServiceCheck: vi.fn(),
  deleteServiceCheck: deleteCheckMock,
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
        <ServiceChecksPanel targetId={8} host="10.0.0.8" protocol="icmp" port={null} />
      </QueryClientProvider>,
    )

    await userEvent.type(screen.getByLabelText('Name'), 'Web service')
    await userEvent.click(screen.getByRole('button', { name: 'Add check' }))

    expect(createCheckMock).toHaveBeenCalledWith(
      expect.objectContaining({
        target_id: 8,
        name: 'Web service',
        kind: 'http',
        config: expect.objectContaining({ url: 'http://10.0.0.8/' }),
        interval_seconds: 300,
      }),
    )
  })

  it('rejects malformed configuration without making an API request', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={client}>
        <ServiceChecksPanel targetId={8} host="10.0.0.8" protocol="icmp" port={null} />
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

  it('uses the target TCP port and HTTPS only for port 443', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={client}>
        <ServiceChecksPanel targetId={8} host="10.0.0.8" protocol="tcp" port={80} />
      </QueryClientProvider>,
    )

    await userEvent.type(screen.getByLabelText('Name'), 'Web service')
    await userEvent.click(screen.getByRole('button', { name: 'Add check' }))
    expect(createCheckMock).toHaveBeenCalledWith(
      expect.objectContaining({
        config: expect.objectContaining({ url: 'http://10.0.0.8:80/' }),
      }),
    )
  })

  it('uses the target SMTP port and implicit TLS for port 465', async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={client}>
        <ServiceChecksPanel targetId={8} host="smtp.example.com" protocol="tcp" port={465} />
      </QueryClientProvider>,
    )

    await userEvent.type(screen.getByLabelText('Name'), 'SMTP service')
    await userEvent.selectOptions(screen.getByLabelText('Check type'), 'smtp')
    await userEvent.click(screen.getByRole('button', { name: 'Add check' }))
    expect(createCheckMock).toHaveBeenCalledWith(
      expect.objectContaining({
        config: expect.objectContaining({
          port: 465,
          starttls: false,
          implicit_tls: true,
        }),
      }),
    )
  })

  it('asks before deleting a service check', async () => {
    fetchChecksMock.mockResolvedValue([
      {
        id: 12,
        target_id: 8,
        name: 'Web service',
        kind: 'http',
        config_json: {},
        interval_seconds: 300,
        enabled: true,
        next_run_at: null,
        last_run_at: null,
        created_at: '2027-01-01T00:00:00Z',
        updated_at: '2027-01-01T00:00:00Z',
      },
    ])
    const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
    render(
      <QueryClientProvider client={client}>
        <ServiceChecksPanel targetId={8} host="10.0.0.8" protocol="icmp" port={null} />
      </QueryClientProvider>,
    )

    await userEvent.click(await screen.findByRole('button', { name: 'Delete' }))
    expect(confirm).toHaveBeenCalled()
    expect(deleteCheckMock).not.toHaveBeenCalled()
  })
})
