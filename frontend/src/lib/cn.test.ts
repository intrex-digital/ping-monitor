import { describe, expect, it } from 'vitest'

import { cn } from './cn'

describe('cn', () => {
  it('joins the classes that are present', () => {
    expect(cn('base', 'extra')).toBe('base extra')
  })

  it('drops empty values so callers can use conditions', () => {
    expect(cn('base', false, null, undefined, '')).toBe('base')
  })
})
