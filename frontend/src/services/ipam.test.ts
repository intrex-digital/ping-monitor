import { afterEach, describe, expect, it, vi } from 'vitest'

import { fetchIpamAssignments, fetchIpamAssignmentHistory } from './ipam'

function respond(body: unknown) {
  return {
    status: 200,
    ok: true,
    json: async () => body,
  } as unknown as Response
}

describe('IPAM assignment history services', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('keeps the exact-prefix endpoint compatible', async () => {
    const fetchMock = vi.fn().mockResolvedValue(respond([]))
    vi.stubGlobal('fetch', fetchMock)

    await fetchIpamAssignments(42)

    expect(fetchMock.mock.calls[0]?.[0]).toBe('/api/ipam/prefixes/42/assignments')
  })

  it('sends all-history filters as server query parameters', async () => {
    const fetchMock = vi.fn().mockResolvedValue(respond([]))
    vi.stubGlobal('fetch', fetchMock)

    await fetchIpamAssignmentHistory({
      customer_id: 7,
      root_prefix_id: 8,
      subnet_id: 9,
      status: 'released',
      assignment_kind: 'sub-allocation',
      search: 'customer / reference',
      start_date_from: '2027-01-01',
      start_date_to: '2027-01-31',
      end_date_from: '2027-02-01',
      end_date_to: '2027-02-28',
    })

    const url = new URL(fetchMock.mock.calls[0]?.[0] as string, 'http://localhost')
    expect(url.pathname).toBe('/api/ipam/assignments')
    expect(Object.fromEntries(url.searchParams)).toEqual({
      customer_id: '7',
      root_prefix_id: '8',
      subnet_id: '9',
      status: 'released',
      assignment_kind: 'sub-allocation',
      search: 'customer / reference',
      start_date_from: '2027-01-01',
      start_date_to: '2027-01-31',
      end_date_from: '2027-02-01',
      end_date_to: '2027-02-28',
    })
  })
})
