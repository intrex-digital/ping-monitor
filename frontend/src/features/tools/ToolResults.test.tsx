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

  it('renders a MAC lookup with the IEEE vendor and assignment', () => {
    render(
      <ToolResults
        tool="mac_lookup"
        events={[]}
        lookupResult={undefined}
        macResult={event({
          tool: 'mac_lookup',
          event: 'result',
          address: 'AA:BB:CC:DD:EE:FF',
          vendor: 'IEEE Demo Vendor',
          prefix: 'aabbccdde',
          bits: 36,
          registry: 'MA-S',
          detail: 'IEEE Demo Vendor (MA-S, 36-bit prefix)',
        })}
      />,
    )

    expect(screen.getByText('IEEE Demo Vendor')).toBeInTheDocument()
    expect(screen.getByText(/aabbccdde/)).toBeInTheDocument()
    expect(screen.getByText('AA:BB:CC:DD:EE:FF')).toBeInTheDocument()
  })

  it('renders MX records with preference and TTL', () => {
    render(
      <ToolResults
        tool="mx_lookup"
        events={[]}
        lookupResult={undefined}
        mxResult={event({
          tool: 'mx_lookup',
          event: 'result',
          query: 'example.com',
          resolver: '10.0.0.1',
          records: [{ preference: 10, exchange: 'mail.example.com', ttl: 300 }],
        })}
      />,
    )

    expect(screen.getByText('mail.example.com')).toBeInTheDocument()
    expect(screen.getByText('10')).toBeInTheDocument()
    expect(screen.getByText('300 s')).toBeInTheDocument()
  })

  it('renders a read-only SNTP check with its offset and delay', () => {
    render(
      <ToolResults
        tool="sntp_lookup"
        events={[]}
        lookupResult={undefined}
        sntpResult={event({
          tool: 'sntp_lookup',
          event: 'result',
          address: '10.0.0.1',
          stratum: 2,
          reference: 'GPS',
          offset_ms: -1.5,
          delay_ms: 2.25,
          detail: 'read-only, the clock was not changed',
        })}
      />,
    )

    expect(screen.getByText('10.0.0.1')).toBeInTheDocument()
    expect(screen.getByText('-1.500 ms')).toBeInTheDocument()
    expect(screen.getByText(/read-only/)).toBeInTheDocument()
  })
})
