import type { TargetProtocol, TargetState } from './target'

/** The shapes the host API returns. */

export interface Host {
  readonly id: number
  readonly name: string
  readonly address: string
  readonly group_name: string | null
  readonly notes: string | null
  readonly enabled: boolean
  readonly created_at: string
  readonly updated_at: string
  readonly target_id: number | null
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
  readonly state: TargetState | null
  readonly loss_10m: number | null
}

export interface HostInput {
  name: string
  address: string
  group_name?: string | null
  notes?: string | null
  enabled?: boolean
  protocol?: TargetProtocol
  port?: number | null
  interval_ms?: number
  timeout_ms?: number
  payload_bytes?: number
  df_flag?: boolean
  dscp?: number
  dns_check_enabled?: boolean
  subnet?: string | null
  tags_json?: Record<string, unknown>
  auto_trace_profile?: 'default' | 'clean' | 'noisy'
  alert_overrides_json?: Record<string, unknown>
}

export type ImportStatus = 'valid' | 'duplicate' | 'invalid'

export interface ImportRow {
  readonly line: number
  readonly name: string
  readonly address: string
  readonly group_name: string | null
  readonly notes: string | null
  readonly status: ImportStatus
  readonly reason: string | null
}

export interface ImportPreview {
  readonly rows: readonly ImportRow[]
  readonly encoding: string
  readonly delimiter: string
  readonly had_header: boolean
  readonly valid_count: number
  readonly duplicate_count: number
  readonly invalid_count: number
}

export interface ImportResult {
  readonly imported: number
  readonly duplicates: number
  readonly invalid: number
}
