import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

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

  it('renders server egress by family and pivots an address into the blacklist check', () => {
    const onPivot = vi.fn()
    render(
      <ToolResults
        tool="whatismyip"
        events={[]}
        lookupResult={undefined}
        whatismyipResult={event({
          tool: 'whatismyip',
          event: 'result',
          rows: [
            {
              family: 'IPv4',
              address: '203.0.113.10',
              status: 'available',
              source: 'ipify',
              duration_ms: 12.5,
            },
            {
              family: 'IPv6',
              address: null,
              status: 'unavailable',
              source: 'ipify',
              duration_ms: 100,
              error: 'IPv6 is unavailable',
            },
          ],
        })}
        onPivot={onPivot}
      />,
    )

    expect(screen.getByText('203.0.113.10')).toBeInTheDocument()
    expect(screen.getByText('IPv6 is unavailable')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /check blacklist/i }))
    expect(onPivot).toHaveBeenCalledWith('ip_blacklist', '203.0.113.10')
  })

  it('distinguishes listed, clear, and unsupported DNSBL outcomes', () => {
    render(
      <ToolResults
        tool="ip_blacklist"
        events={[]}
        lookupResult={undefined}
        ipBlacklistResult={event({
          tool: 'ip_blacklist',
          event: 'result',
          address: '8.8.8.8',
          found: 1,
          rows: [
            {
              source: 'spamcop',
              name: 'SpamCop SCBL',
              zone: 'bl.spamcop.net',
              documentation_url: 'https://www.spamcop.net/bl.shtml',
              address: '8.8.8.8',
              listed: true,
              response_codes: ['127.0.0.2'],
              resolver: '1.1.1.1',
              duration_ms: 5,
              status: 'listed',
            },
            {
              source: 'psbl',
              name: 'Passive Spam Block List (PSBL)',
              zone: 'psbl.surriel.com',
              documentation_url: 'https://psbl.org/howto',
              address: '8.8.8.8',
              listed: false,
              response_codes: [],
              resolver: '1.1.1.1',
              duration_ms: 8,
              status: 'clear',
            },
            {
              source: 'ipv6-only',
              name: 'Example IPv6 DNSBL',
              zone: 'example.test',
              documentation_url: 'https://example.test',
              address: '8.8.8.8',
              listed: null,
              response_codes: [],
              resolver: null,
              duration_ms: 0,
              status: 'unsupported',
            },
          ],
        })}
      />,
    )

    expect(screen.getByText('Listed')).toBeInTheDocument()
    expect(screen.getByText('Not listed')).toBeInTheDocument()
    expect(screen.getByText('Unsupported')).toBeInTheDocument()
    expect(screen.getByText('127.0.0.2')).toBeInTheDocument()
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

  it('renders port scan summary and per-port states', () => {
    render(
      <ToolResults
        tool="port_scan"
        events={[]}
        lookupResult={undefined}
        portResult={event({
          tool: 'port_scan',
          event: 'result',
          address: '127.0.0.1',
          scope: 'local',
          scanned: 2,
          rows: [
            { port: 22, state: 'open', rtt_ms: 1.2 },
            { port: 80, state: 'closed', detail: 'Connection refused' },
          ],
          detail: '1 open, 1 closed, 0 filtered',
        })}
      />,
    )

    expect(screen.getByText('127.0.0.1')).toBeInTheDocument()
    expect(screen.getByText('open')).toBeInTheDocument()
    expect(screen.getByText('closed')).toBeInTheDocument()
  })

  it('renders IP lookup sections with sources and attribution', () => {
    render(
      <ToolResults
        tool="ip_lookup"
        events={[]}
        lookupResult={undefined}
        ipResult={event({
          tool: 'ip_lookup',
          event: 'result',
          address: '8.8.8.8',
          scope: 'public',
          hostname: 'dns.google',
          country: 'United States',
          country_code: 'US',
          continent: 'North America (NA)',
          region: 'California',
          city: 'Mountain View',
          postal: '94043',
          coordinates: '38.0088,-122.1175',
          timezone: 'America/Los_Angeles',
          org: 'Google LLC',
          asn: 'AS15169',
          as_domain: 'google.com',
          anycast: true,
          attribution: 'IP data by IPinfo (https://ipinfo.io)',
          sources: [{ source: 'ipinfo_free+ipinfo_lite', ok: true, status: 'ok' }],
        })}
      />,
    )

    expect(screen.getAllByText('8.8.8.8').length).toBeGreaterThanOrEqual(2)
    expect(screen.getByText('dns.google')).toBeInTheDocument()
    expect(
      screen.getAllByText('Mountain View, California, United States (US), 94043').length,
    ).toBeGreaterThanOrEqual(1)
    expect(screen.getByText('AS15169 (google.com)')).toBeInTheDocument()
    expect(screen.getAllByText('Google LLC').length).toBeGreaterThanOrEqual(1)
    expect(screen.getByText(/IPinfo/)).toBeInTheDocument()
  })

  it('renders domain WHOIS with explicit redacted registrant', () => {
    render(
      <ToolResults
        tool="domain_whois"
        events={[]}
        lookupResult={undefined}
        whoisResult={event({
          tool: 'domain_whois',
          event: 'result',
          domain: 'example.com',
          registrar: 'Example Registrar',
          registrant: 'redacted',
          name_servers: ['ns1.example.com'],
          source: 'rdap',
        })}
      />,
    )

    expect(screen.getByText('example.com')).toBeInTheDocument()
    expect(screen.getByText('Example Registrar')).toBeInTheDocument()
    expect(screen.getByText('redacted')).toBeInTheDocument()
  })

  it('renders BGP prefix tables and validated HE.net external graph links', () => {
    const { rerender } = render(
      <ToolResults
        tool="bgp_info"
        events={[]}
        lookupResult={undefined}
        bgpResult={event({
          tool: 'bgp_info',
          event: 'result',
          asn: 'AS15169',
          view: 'prefix4',
          rows: [{ prefix: '8.8.8.0/24', af: 'IPv4', origin: 'AS15169', rpki: 'valid' }],
        })}
      />,
    )

    expect(screen.getByText('8.8.8.0/24')).toBeInTheDocument()

    rerender(
      <ToolResults
        tool="bgp_info"
        events={[]}
        lookupResult={undefined}
        bgpResult={event({
          tool: 'bgp_info',
          event: 'result',
          asn: 'AS15169',
          view: 'graph4',
          he_net_url: 'https://bgp.he.net/AS15169#_graph4',
          note: 'Opens externally on bgp.he.net',
        })}
      />,
    )

    const link = screen.getByRole('link', { name: /bgp\.he\.net\/AS15169#_graph4/ })
    expect(link).toHaveAttribute('href', 'https://bgp.he.net/AS15169#_graph4')
  })

  it('renders DNS lookup records with type, name, value and TTL', () => {
    render(
      <ToolResults
        tool="dns_lookup"
        events={[]}
        lookupResult={undefined}
        dnsResult={event({
          tool: 'dns_lookup',
          event: 'result',
          query: 'example.com',
          record_type: 'ALL',
          resolver: '1.1.1.1',
          lookup_ms: 12.5,
          dns_records: [
            { type: 'A', name: 'example.com', value: '93.184.216.34', ttl: 300 },
            { type: 'MX', name: 'example.com', value: '10 mail.example.com', ttl: 600 },
          ],
        })}
      />,
    )

    expect(screen.getByText('1.1.1.1')).toBeInTheDocument()
    expect(screen.getByText('93.184.216.34')).toBeInTheDocument()
    expect(screen.getByText('10 mail.example.com')).toBeInTheDocument()
  })

  it('renders SNTP pool table with endpoint IP, timestamps, delay and offset', () => {
    render(
      <ToolResults
        tool="sntp_lookup"
        events={[]}
        lookupResult={undefined}
        sntpResult={event({
          tool: 'sntp_lookup',
          event: 'result',
          organization: 'pool.ntp.org',
          rows: [
            {
              server: '0.pool.ntp.org',
              endpoint_ip: '203.0.113.10',
              network_time: '2026-12-19T10:00:00.000Z',
              local_start_time: '2026-12-19T09:59:59.990Z',
              local_end_time: '2026-12-19T10:00:00.005Z',
              delay_ms: 15.0,
              offset_ms: -2.5,
              stratum: 2,
            },
          ],
          detail: '1/1 NTP server(s) responded for pool.ntp.org',
        })}
      />,
    )

    expect(screen.getByText('0.pool.ntp.org')).toBeInTheDocument()
    expect(screen.getByText('203.0.113.10')).toBeInTheDocument()
    expect(screen.getAllByText('15.000 ms').length).toBeGreaterThanOrEqual(2)
    expect(screen.getByText('-2.500 ms')).toBeInTheDocument()
    expect(screen.getByText('Endpoint IP')).toBeInTheDocument()
    expect(screen.getByText('Network Time')).toBeInTheDocument()
    expect(screen.getByText('Local Start Time')).toBeInTheDocument()
    expect(screen.getByText('Local End Time')).toBeInTheDocument()
    expect(screen.getByText('Round Trip Delay')).toBeInTheDocument()
  })

  it('renders interactive BGP graph when graph data is provided', () => {
    render(
      <ToolResults
        tool="bgp_info"
        events={[]}
        lookupResult={undefined}
        bgpResult={event({
          tool: 'bgp_info',
          event: 'result',
          asn: 'AS15169',
          view: 'graph4',
          he_net_url: 'https://bgp.he.net/AS15169#_graph4',
          graph: {
            root_asn: 'AS15169',
            root_label: 'GOOGLE',
            af: 'IPv4',
            nodes: [
              { id: 'AS15169', asn: 'AS15169', label: 'GOOGLE', role: 'target', peers: 2 },
              { id: 'AS3356', asn: 'AS3356', label: 'AS3356', role: 'upstream', peers: 100 },
              { id: 'AS13335', asn: 'AS13335', label: 'AS13335', role: 'peer', peers: 80 },
            ],
            edges: [
              { from: 'AS3356', to: 'AS15169', role: 'upstream', peers: 100 },
              { from: 'AS13335', to: 'AS15169', role: 'peer', peers: 80 },
            ],
            summary: {
              upstreams: 1,
              peers: 1,
              downstreams: 0,
              total: 2,
              truncated: false,
            },
          },
          rows: [
            { peer_asn: 'AS3356', role: 'upstream', af: 'IPv4', peers: 100, power: 200 },
            { peer_asn: 'AS13335', role: 'peer', af: 'IPv4', peers: 80, power: 150 },
          ],
          note: '2 BGP neighbour(s) on IPv4 from RIPEstat',
        })}
      />,
    )

    expect(
      screen.getByRole('img', { name: /BGP propagation graph for AS15169/i }),
    ).toBeInTheDocument()
    expect(screen.getByText('Upstreams (1)')).toBeInTheDocument()
    expect(screen.getByText('Peers (1)')).toBeInTheDocument()

    const upstreamNode = screen.getByRole('button', { name: /AS3356/i })
    fireEvent.mouseEnter(upstreamNode)
    expect(screen.getByRole('tooltip')).toHaveTextContent('AS3356')
  })

  it('renders description column in BGP prefixes and peers tables', () => {
    const { rerender } = render(
      <ToolResults
        tool="bgp_info"
        events={[]}
        lookupResult={undefined}
        bgpResult={event({
          tool: 'bgp_info',
          event: 'result',
          asn: 'AS15169',
          view: 'prefix4',
          rows: [
            {
              prefix: '8.8.8.0/24',
              af: 'IPv4',
              origin: 'AS15169',
              description: 'GOOGLE',
              rpki: 'valid',
            },
          ],
        })}
      />,
    )

    expect(screen.getByText('Description')).toBeInTheDocument()
    expect(screen.getByText('GOOGLE')).toBeInTheDocument()

    rerender(
      <ToolResults
        tool="bgp_info"
        events={[]}
        lookupResult={undefined}
        bgpResult={event({
          tool: 'bgp_info',
          event: 'result',
          asn: 'AS15169',
          view: 'peer4',
          rows: [
            {
              peer_asn: 'AS3356',
              af: 'IPv4',
              description: 'LEVEL3',
              country: 'US',
            },
          ],
        })}
      />,
    )

    expect(screen.getByText('Description')).toBeInTheDocument()
    expect(screen.getByText('LEVEL3')).toBeInTheDocument()
  })
})
