/** The live channel messages and the tool runs they describe. */

export type ToolName = 'ping' | 'traceroute' | 'pathping' | 'nslookup'

export type ToolEventName = 'started' | 'line' | 'hop' | 'result' | 'finished' | 'failed'

export interface ToolEvent {
  readonly type: 'tool'
  readonly run_id: string
  readonly tool: ToolName
  readonly event: ToolEventName
  readonly address?: string
  readonly sequence?: number
  readonly hop?: number
  readonly outcome?: string
  readonly rtt_ms?: number | null
  readonly error?: string | null
  readonly reached?: boolean
  readonly status?: number | null
  readonly status_text?: string | null
  readonly timeout_ms?: number
  readonly at?: string
  readonly count?: number
  readonly sent?: number
  readonly received?: number
  readonly loss_pct?: number
  readonly hops?: number
  readonly probes?: number
  readonly duration_ms?: number
  readonly query?: string
  readonly addresses?: readonly string[]
  readonly lookup_ms?: number
  readonly detail?: string
  readonly min_rtt_ms?: number | null
  readonly avg_rtt_ms?: number | null
  readonly max_rtt_ms?: number | null
  readonly jitter_ms?: number | null
  readonly started_at?: string
  readonly finished_at?: string
  readonly statuses?: readonly string[]
  readonly ok?: boolean
  readonly found?: number
  readonly resolver?: string
}
