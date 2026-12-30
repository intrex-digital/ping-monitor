/** The version 2 target API shapes. */

export type TargetProtocol = 'icmp' | 'tcp' | 'udp'
export type HealthState = 'up' | 'degraded' | 'down' | 'unknown'

export interface TargetState {
  readonly health_state: HealthState
  readonly state_since: string
  readonly last_rtt_us: number | null
  readonly current_loss_streak: number
  readonly flap_count_1h: number
  readonly last_sample_at: string | null
  readonly updated_at: string
}

export interface Target {
  readonly id: number
  readonly name: string
  readonly host_or_ip: string
  readonly site: string | null
  readonly site_id: number | null
  readonly notes: string | null
  readonly subnet: string | null
  readonly tags_json: Record<string, unknown>
  readonly protocol: TargetProtocol
  readonly port: number | null
  readonly interval_ms: number
  readonly timeout_ms: number
  readonly payload_bytes: number
  readonly df_flag: boolean
  readonly dscp: number
  readonly dns_check_enabled: boolean
  readonly auto_trace_profile: 'default' | 'clean' | 'noisy'
  readonly alert_overrides_json: Record<string, unknown>
  readonly enabled: boolean
  readonly show_in_target_list: boolean
  readonly created_at: string
  readonly updated_at: string
}

export interface TargetSummary extends Target {
  readonly state: TargetState | null
  readonly loss_10m: number | null
  readonly firing_incidents: number
  readonly highest_severity: 'warning' | 'critical' | null
}

export interface TargetInput {
  name: string
  host_or_ip: string
  site?: string | null
  notes?: string | null
  subnet?: string | null
  tags_json?: Record<string, unknown>
  protocol?: TargetProtocol
  port?: number | null
  interval_ms?: number
  timeout_ms?: number
  payload_bytes?: number
  df_flag?: boolean
  dscp?: number
  dns_check_enabled?: boolean
  auto_trace_profile?: 'default' | 'clean' | 'noisy'
  alert_overrides_json?: Record<string, unknown>
  enabled?: boolean
  show_in_target_list?: boolean
}

export interface TargetSample {
  readonly ts: string
  readonly status: number
  readonly rtt_us: number | null
  readonly dns_lookup_us: number | null
  readonly ttl: number | null
  readonly icmp_type: number | null
  readonly icmp_code: number | null
  readonly error_detail: string | null
}

export interface SeriesPoint {
  readonly bucket_start: string
  readonly sent_count: number
  readonly ok_count: number
  readonly loss_pct: number
  readonly rtt_avg_us: number | null
  readonly rtt_p95_us: number | null
  readonly rtt_p99_us: number | null
  readonly jitter_us: number | null
}

export interface TargetSeries {
  readonly target_id: number
  readonly range: string
  readonly step: string
  readonly points: readonly SeriesPoint[]
}
