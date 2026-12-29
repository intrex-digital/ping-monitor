import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { QueryError } from './QueryError'

describe('QueryError', () => {
  it('shows the request failure and lets the user retry', async () => {
    const onRetry = vi.fn()
    render(
      <QueryError resource="targets" error={new Error('Server unavailable')} onRetry={onRetry} />,
    )

    expect(screen.getByRole('alert')).toHaveTextContent(
      'Could not load targets: Server unavailable',
    )
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))

    expect(onRetry).toHaveBeenCalledOnce()
  })
})
