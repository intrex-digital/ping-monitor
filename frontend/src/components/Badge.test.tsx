import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { Badge } from './Badge'

describe('Badge', () => {
  it('shows the word as well as the colour', () => {
    render(<Badge tone="down">Down</Badge>)

    expect(screen.getByText('Down')).toHaveClass('text-status-down')
  })

  it('keeps the status icon decorative for screen readers', () => {
    render(<Badge tone="up">Up</Badge>)

    const icon = screen.getByText('Up').querySelector('svg')
    expect(icon).toHaveAttribute('aria-hidden', 'true')
  })

  it('renders each status tone', () => {
    const tones = ['neutral', 'up', 'down', 'warning', 'paused'] as const

    for (const tone of tones) {
      const { unmount } = render(<Badge tone={tone}>{tone}</Badge>)
      expect(screen.getByText(tone)).toBeInTheDocument()
      unmount()
    }
  })
})
