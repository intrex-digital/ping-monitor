/** The on-demand network tools. The run streams back over the live channel. */

import { request } from './api'

export interface RunStarted {
  readonly run_id: string
}

export function startPing(address: string, count: number): Promise<RunStarted> {
  return request<RunStarted>('/api/tools/ping', {
    method: 'POST',
    body: JSON.stringify({ address, count }),
  })
}

export function startTraceroute(address: string): Promise<RunStarted> {
  return request<RunStarted>('/api/tools/traceroute', {
    method: 'POST',
    body: JSON.stringify({ address }),
  })
}

export function startPathping(address: string): Promise<RunStarted> {
  return request<RunStarted>('/api/tools/pathping', {
    method: 'POST',
    body: JSON.stringify({ address }),
  })
}

export function startNslookup(address: string): Promise<RunStarted> {
  return request<RunStarted>('/api/tools/nslookup', {
    method: 'POST',
    body: JSON.stringify({ address }),
  })
}
