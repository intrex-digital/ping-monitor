import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { Input } from './Input'

describe('Input', () => {
  it('gives the field a real label', () => {
    render(<Input label="Address" defaultValue="10.0.0.1" />)

    expect(screen.getByLabelText('Address')).toHaveValue('10.0.0.1')
  })

  it('shows an error below the field and marks it invalid', () => {
    render(<Input label="Address" error="Enter a valid IPv4 address or hostname" />)

    const input = screen.getByLabelText('Address')
    expect(input).toHaveAttribute('aria-invalid', 'true')
    expect(input).toHaveAccessibleDescription('Enter a valid IPv4 address or hostname')
    expect(input).toHaveClass('border-danger')
  })

  it('describes the field with its hint while there is no error', () => {
    render(<Input label="Port" hint="Default 59698" />)

    const input = screen.getByLabelText('Port')
    expect(input).toHaveAccessibleDescription('Default 59698')
    expect(input).not.toHaveAttribute('aria-invalid')
  })
})
