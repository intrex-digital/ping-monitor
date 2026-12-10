import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { Button } from './Button'

describe('Button', () => {
  it('runs its handler when pressed', async () => {
    const onClick = vi.fn()
    render(<Button onClick={onClick}>Add host</Button>)

    await userEvent.click(screen.getByRole('button', { name: 'Add host' }))

    expect(onClick).toHaveBeenCalledOnce()
  })

  it('uses the destructive fill for a destructive action', () => {
    render(<Button variant="destructive">Remove host</Button>)

    expect(screen.getByRole('button', { name: 'Remove host' })).toHaveClass('bg-danger')
  })

  it('is disabled and busy while loading', () => {
    render(<Button isLoading>Save</Button>)

    const button = screen.getByRole('button', { name: 'Save' })
    expect(button).toBeDisabled()
    expect(button).toHaveAttribute('aria-busy', 'true')
  })

  it('does nothing while disabled', async () => {
    const onClick = vi.fn()
    render(
      <Button disabled onClick={onClick}>
        Save
      </Button>,
    )

    await userEvent.click(screen.getByRole('button', { name: 'Save' }))

    expect(onClick).not.toHaveBeenCalled()
  })
})
