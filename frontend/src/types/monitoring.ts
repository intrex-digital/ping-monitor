/** The shapes the live channel, statistics, logs and settings return. */

export type HostLiveState = 'up' | 'degraded' | 'down' | 'paused'

export interface HostStatus {
  readonly host_id: number
  readonly state: HostLiveState
  readonly rtt_ms: number | null
  readonly failures: number
  /** Loss over the last five minutes; absent from an older server. */
  readonly loss_percent?: number
  /** When the displayed state began, for the status duration. */
  readonly state_since?: string | null
  /** Totals since the engine started or the last reset. */
  readonly sent?: number
  readonly received?: number
  /** The same counters for the last ten minutes. */
  readonly sent_10m?: number
  readonly received_10m?: number
  readonly loss_10m?: number
}

export interface Snapshot {
  readonly at: string
  readonly hosts: readonly HostStatus[]
}

export interface LatencyPoint {
  readonly sent_at: string
  readonly outcome: string
  readonly rtt_ms: number | null
}

export type StatisticsRange = '1h' | '24h' | '7d'

export interface HostStatistics {
  readonly host_id: number
  readonly start: string
  readonly end: string
  readonly sent: number
  readonly received: number
  readonly success_percent: number
  readonly loss_percent: number
  readonly min_rtt_ms: number | null
  readonly avg_rtt_ms: number | null
  readonly max_rtt_ms: number | null
  readonly latency: readonly LatencyPoint[]
}

export interface LogEvent {
  readonly id: number
  readonly host_id: number
  readonly host_name: string
  readonly down_at: string
  readonly up_at: string | null
  readonly duration_seconds: number | null
}

export interface Settings {
  interval_seconds: number
  retry_seconds: number
  timeout_ms: number
  failure_threshold: number
  warning_latency_ms: number
  warning_loss_percent: number
  external_lookups?: boolean
  external_http_checks?: boolean
  rdap_lookups?: boolean
  port_scan_remote?: boolean
  sntp_server?: string
  dns_resolver?: string
  dns_resolver_secondary?: string
  ipinfo_configured?: boolean
  ipinfo_token?: string
  public_status_enabled?: boolean
  public_profile_firewall_explicit?: boolean
  backup_enabled?: boolean
  backup_interval_hours?: number
  backup_retention_count?: number
  log_max_bytes?: number
  log_backup_count?: number
}

export interface EngineStatus {
  readonly running: boolean
  readonly state: 'running' | 'starting' | 'stopped'
  readonly hosts: number
  readonly last_error: string | null
}

export interface UpdateCheckResponse {
  readonly current_version: string
  readonly latest_version: string
  readonly update_available: boolean
  readonly install_mode: 'source' | 'packaged'
  readonly release_name: string
  readonly release_url: string
  readonly published_at: string | null
  readonly release_notes: string
  readonly installer_url: string | null
  readonly installer_size_bytes: number | null
  readonly installer_sha256?: string | null
  readonly checked_at: string
}

export interface UpdateApplyResponse {
  readonly status: 'up_to_date' | 'updated' | 'download_ready' | 'installing'
  readonly install_mode: 'source' | 'packaged'
  readonly current_version: string
  readonly target_version: string
  readonly message: string
  readonly restart_required: boolean
  readonly download_url: string | null
  readonly installer_filename: string | null
}
