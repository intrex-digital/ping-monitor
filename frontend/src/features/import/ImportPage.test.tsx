import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { ImportPage } from './ImportPage'

const previewMock = vi.hoisted(() => vi.fn())
const runImportMock = vi.hoisted(() => vi.fn())

vi.mock('@/services/hosts', () => ({
  SAMPLE_FILE_URL: '/api/hosts/import/sample',
  previewImport: previewMock,
  runImport: runImportMock,
}))

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })

  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <ImportPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

function csvFile(): File {
  return new File(['name,address\ncore-1,10.0.0.1\n'], 'hosts.csv', { type: 'text/csv' })
}

const PREVIEW = {
  rows: [
    {
      line: 2,
      name: 'core-1',
      address: '10.0.0.1',
      group_name: null,
      notes: null,
      status: 'valid' as const,
      reason: null,
    },
    {
      line: 3,
      name: 'dupe',
      address: '10.0.0.1',
      group_name: null,
      notes: null,
      status: 'duplicate' as const,
      reason: '10.0.0.1 is already on the list',
    },
    {
      line: 4,
      name: 'broken',
      address: '10.0.0.256',
      group_name: null,
      notes: null,
      status: 'invalid' as const,
      reason: 'Enter a valid IPv4 address or hostname',
    },
  ],
  encoding: 'utf-8',
  delimiter: ',',
  had_header: true,
  valid_count: 1,
  duplicate_count: 1,
  invalid_count: 1,
}

describe('ImportPage', () => {
  beforeEach(() => {
    previewMock.mockReset()
    runImportMock.mockReset()
  })

  it('offers a sample file to download', () => {
    renderPage()

    expect(screen.getByRole('link', { name: 'Download a sample file' })).toHaveAttribute(
      'href',
      '/api/hosts/import/sample',
    )
  })

  it('shows what will happen before anything is written', async () => {
    previewMock.mockResolvedValue(PREVIEW)
    renderPage()

    await userEvent.upload(screen.getByLabelText('File'), csvFile())

    expect(await screen.findByText('1 will be added')).toBeInTheDocument()
    expect(screen.getByText('1 duplicate')).toBeInTheDocument()
    expect(screen.getByText('1 invalid')).toBeInTheDocument()
    expect(screen.getByText('Enter a valid IPv4 address or hostname')).toBeInTheDocument()
  })

  it('writes only when the user confirms', async () => {
    previewMock.mockResolvedValue(PREVIEW)
    runImportMock.mockResolvedValue({ imported: 1, duplicates: 1, invalid: 1 })
    renderPage()

    await userEvent.upload(screen.getByLabelText('File'), csvFile())
    expect(previewMock).toHaveBeenCalled()
    expect(runImportMock).not.toHaveBeenCalled()

    await userEvent.click(await screen.findByRole('button', { name: 'Add 1 host' }))

    expect(runImportMock).toHaveBeenCalled()
    expect(await screen.findByText(/Added 1 host/)).toBeInTheDocument()
  })

  it('will not offer to import a file with nothing valid in it', async () => {
    previewMock.mockResolvedValue({ ...PREVIEW, valid_count: 0 })
    renderPage()

    await userEvent.upload(screen.getByLabelText('File'), csvFile())

    expect(await screen.findByRole('button', { name: 'Add 0 hosts' })).toBeDisabled()
  })
})
