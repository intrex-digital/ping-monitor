export type ServiceCheckKind = 'http' | 'dns' | 'smtp' | 'tls' | 'domain'

export interface ServiceCheck {
  id: number
  target_id: number
  name: string
  kind: ServiceCheckKind
  config_json: Record<string, unknown>
  interval_seconds: number
  enabled: boolean
  next_run_at: string | null
  last_run_at: string | null
  created_at: string
  updated_at: string
}

export interface ServiceCheckResult {
  id: number
  check_id: number
  target_id: number
  checked_at: string
  ok: boolean
  duration_ms: number
  status: string
  details_json: Record<string, unknown>
  error_detail: string | null
}

export interface ServiceCheckRollup {
  check_id: number
  target_id: number
  bucket_start: string
  sent_count: number
  ok_count: number
  total_duration_ms: number
  max_duration_ms: number
}

export interface ServiceCheckInput {
  target_id: number
  name: string
  kind: ServiceCheckKind
  config: Record<string, unknown>
  interval_seconds: number
  enabled: boolean
}
