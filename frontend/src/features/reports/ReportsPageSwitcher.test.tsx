import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { ReportsPageSwitcher } from './ReportsPageSwitcher'

describe('ReportsPageSwitcher', () => {
  it('switches between Build report and Scheduled delivery', () => {
    const onView = vi.fn()
    const { rerender } = render(<ReportsPageSwitcher view="build" onView={onView} />)

    expect(screen.getByRole('tab', { name: 'Build report' })).toHaveAttribute(
      'aria-selected',
      'true',
    )
    fireEvent.click(screen.getByRole('tab', { name: 'Scheduled delivery' }))
    expect(onView).toHaveBeenCalledWith('scheduled')

    rerender(<ReportsPageSwitcher view="scheduled" onView={onView} />)
    expect(screen.getByRole('tab', { name: 'Scheduled delivery' })).toHaveAttribute(
      'aria-selected',
      'true',
    )
  })

  it('supports arrow-key navigation', () => {
    const onView = vi.fn()
    render(<ReportsPageSwitcher view="build" onView={onView} />)

    fireEvent.keyDown(screen.getByRole('tab', { name: 'Build report' }), {
      key: 'ArrowRight',
    })
    expect(onView).toHaveBeenCalledWith('scheduled')
  })
})
