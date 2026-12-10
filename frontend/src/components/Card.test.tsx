import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { Card } from './Card'

describe('Card', () => {
  it('renders its contents on the card surface', () => {
    render(<Card>Total hosts</Card>)

    const card = screen.getByText('Total hosts')
    expect(card).toHaveClass('rounded-card', 'border-border', 'bg-surface', 'p-4')
  })
})
