/** Alert rule and incident API shapes. */

export type IncidentState = 'firing' | 'resolved'
export type Severity = 'warning' | 'critical'
export type AlertRoute = 'email' | 'chat' | 'page' | 'recovery'
export type AlertProvider = 'smtp' | 'telegram' | 'teams' | 'slack' | 'webhook' | 'sms_webhook'

export interface AlertChannel {
  readonly id: number
  readonly name: string
  readonly route: AlertRoute
  readonly provider: AlertProvider
  readonly enabled: boolean
  readonly configured: boolean
  readonly quiet_start: string | null
  readonly quiet_end: string | null
  readonly timezone: string
}

export interface DeliveryHealth {
  readonly counts: Readonly<Record<string, number>>
  readonly latest_sent_at: string | null
  readonly oldest_pending_at: string | null
}

export interface AlertRule {
  readonly id: number
  readonly name: string
  readonly metric: string
  readonly operator: string
  readonly threshold_value: number
  readonly baseline_multiplier: number | null
  readonly window_seconds: number
  readonly min_samples: number
  readonly clear_window_seconds: number
  readonly severity: Severity
  readonly enabled: boolean
  readonly description: string | null
}

export type AlertMetric =
  'consecutive_timeouts' | 'loss_pct' | 'rtt_p95_us' | 'jitter_us' | 'flap_count_1h'

export interface AlertRuleInput {
  name: string
  metric: AlertMetric
  operator: 'gt' | 'gte' | 'lt' | 'lte'
  threshold_value: number
  baseline_multiplier: number | null
  window_seconds: number
  min_samples: number
  clear_window_seconds: number
  severity: Severity
  enabled: boolean
  description: string | null
}

export interface MaintenanceWindow {
  readonly id: number
  readonly name: string
  readonly starts_at: string
  readonly ends_at: string
  readonly target_id: number | null
  readonly site: string | null
}

export interface MaintenanceWindowInput {
  name: string
  starts_at: string
  ends_at: string
  target_id: number | null
  site: string | null
}

export interface TargetDependency {
  readonly target_id: number
  readonly depends_on_target_id: number
  readonly depends_on_name: string
  readonly depends_on_host: string
}

export interface RuleTestResult {
  readonly target_id: number
  readonly eligible: boolean
  readonly triggered: boolean
  readonly value: number | null
  readonly threshold: number
  readonly sample_count: number
}

export interface OperationalHealth {
  readonly probe: Readonly<Record<string, boolean | number | string | null>>
  readonly retention: Readonly<Record<string, unknown>>
}

export interface Incident {
  readonly id: number
  readonly rule_id: number
  readonly rule_name: string
  readonly target_id: number
  readonly target_name: string
  readonly target_host: string
  readonly worker_id: number
  readonly severity: Severity
  readonly state: IncidentState
  readonly opened_at: string
  readonly resolved_at: string | null
  readonly peak_value: number | null
  readonly last_value: number | null
  readonly sample_count: number
  readonly suppressed: boolean
  readonly suppressed_by: number | null
  readonly dedup_key: string
  readonly group_key: string | null
  readonly parent_incident_id: number | null
  readonly acknowledged_at: string | null
  readonly acknowledged_by: string | null
  readonly last_seen_at: string | null
  readonly escalation_tier: number
  readonly next_escalation_at: string | null
  readonly notification_state: string
  readonly recovery_summary: Record<string, unknown> | null
}
