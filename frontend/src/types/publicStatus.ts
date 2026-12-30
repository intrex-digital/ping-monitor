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

export interface PublicSite {
  readonly id: number
  readonly name: string
  readonly parent_site_id: number | null
}

export interface PublicGroup {
  readonly id: number
  readonly name: string
  readonly parent_group_id: number | null
  readonly site_id: number
}

export interface PublicTarget {
  readonly id: number
  readonly name: string
  readonly status: PublicState
  readonly latency_ms: number | null
}

export interface PublicGroupMembership {
  readonly target_id: number
  readonly group_id: number
}

export interface PublicSnapshot {
  readonly at: string
  readonly hosts: readonly PublicHost[]
  readonly sites: readonly PublicSite[]
  readonly groups: readonly PublicGroup[]
  readonly targets: readonly PublicTarget[]
  readonly memberships: readonly PublicGroupMembership[]
}
