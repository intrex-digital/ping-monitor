import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { Dialog } from './Dialog'

describe('Dialog', () => {
  it('stays open only when `open` is true', () => {
    const { rerender } = render(
      <Dialog open title="Remove host" onClose={() => undefined}>
        Body
      </Dialog>,
    )

    const dialog = screen.getByRole('dialog', { name: 'Remove host' })
    expect(dialog).toHaveAttribute('open')

    rerender(
      <Dialog open={false} title="Remove host" onClose={() => undefined}>
        Body
      </Dialog>,
    )

    expect(screen.queryByRole('dialog', { name: 'Remove host' })).not.toBeInTheDocument()
  })

  it('reports Escape instead of closing itself', () => {
    const onClose = vi.fn()
    render(
      <Dialog open title="Remove host" onClose={onClose}>
        Body
      </Dialog>,
    )

    const dialog = screen.getByRole('dialog', { name: 'Remove host' })
    dialog.dispatchEvent(new Event('cancel', { cancelable: true }))

    expect(onClose).toHaveBeenCalledOnce()
  })

  it('closes when the backdrop is clicked', async () => {
    const onClose = vi.fn()
    render(
      <Dialog open title="Remove host" onClose={onClose}>
        Body
      </Dialog>,
    )

    await userEvent.click(screen.getByRole('dialog', { name: 'Remove host' }))

    expect(onClose).toHaveBeenCalledOnce()
  })

  it('does not close when its contents are clicked', async () => {
    const onClose = vi.fn()
    render(
      <Dialog open title="Remove host" onClose={onClose}>
        <p>Still here</p>
      </Dialog>,
    )

    await userEvent.click(screen.getByText('Still here'))

    expect(onClose).not.toHaveBeenCalled()
  })

  it('renders its footer actions', () => {
    render(
      <Dialog open title="Remove host" onClose={() => undefined} footer={<button>Remove</button>}>
        Body
      </Dialog>,
    )

    expect(screen.getByRole('button', { name: 'Remove' })).toBeInTheDocument()
  })
})
