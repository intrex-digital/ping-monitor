import { describe, expect, it } from 'vitest'

import { TOOL_GROUPS, TOOL_ITEMS, VALID_TOOL_IDS } from './toolCatalog'

describe('tool catalog', () => {
  it('exposes every known tool and nav group', () => {
    expect(TOOL_ITEMS.length).toBeGreaterThan(10)
    expect(VALID_TOOL_IDS.has('ping')).toBe(true)
    expect(VALID_TOOL_IDS.has('path_diagnostics')).toBe(true)
    expect(VALID_TOOL_IDS.has('whatismyip')).toBe(true)
    expect(VALID_TOOL_IDS.has('ip_blacklist')).toBe(true)
    expect(TOOL_GROUPS).toContain('Connectivity')
  })

  it('uses unique tool IDs', () => {
    const ids = TOOL_ITEMS.map((item) => item.id)
    expect(new Set(ids).size).toBe(ids.length)
  })
})
