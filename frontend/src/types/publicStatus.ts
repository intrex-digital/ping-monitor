/** The read-only shape the public status page receives. */

export type PublicState = 'up' | 'degraded' | 'down' | 'paused' | 'unknown'

export interface PublicHost {
  readonly id: number
  readonly description: string
  readonly host: string
  readonly state: PublicState
  readonly rtt_ms: number | null
  readonly loss_percent: number
  readonly state_since: string | null
}

export interface PublicSnapshot {
  readonly at: string
  readonly hosts: readonly PublicHost[]
}
