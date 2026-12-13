import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { ToolResults } from '@/features/tools/ToolResults'
import type { ToolEvent } from '@/types/tools'

function event(overrides: Partial<ToolEvent>): ToolEvent {
  return {
    type: 'tool',
    run_id: 'run-1',
    tool: 'traceroute',
    event: 'hop',
    ...overrides,
  }
}

describe('ToolResults', () => {
  it('renders traceroute hops as a table with readable TTL expiry', () => {
    render(
      <ToolResults
        tool="traceroute"
        events={[
          event({
            hop: 1,
            outcome: 'hop',
            address: '192.168.0.1',
            status_text: 'IP_TTL_EXPIRED_TRANSIT',
            rtt_ms: 4,
          }),
        ]}
        lookupResult={undefined}
      />,
    )

    expect(screen.getByRole('table')).toBeInTheDocument()
    expect(screen.getByText('TTL expired (router)')).toBeInTheDocument()
    expect(screen.getByText('4 ms')).toBeInTheDocument()
    expect(screen.queryByText(/IP_TTL_EXPIRED_TRANSIT/)).not.toBeInTheDocument()
  })

  it('renders pathping probes as a statistical table', () => {
    render(
      <ToolResults
        tool="pathping"
        events={[
          event({
            tool: 'pathping',
            hop: 1,
            outcome: 'hop',
            address: '192.168.0.1',
            sent: 4,
            received: 4,
            loss_pct: 0,
            min_rtt_ms: 4,
            avg_rtt_ms: 5,
            max_rtt_ms: 6,
            jitter_ms: 1,
            status_text: 'IP_TTL_EXPIRED_TRANSIT',
          }),
        ]}
        lookupResult={undefined}
      />,
    )

    expect(screen.getByRole('table')).toBeInTheDocument()
    expect(screen.getByText('4/4')).toBeInTheDocument()
    expect(screen.getByText('TTL expired (router)')).toBeInTheDocument()
  })
})
