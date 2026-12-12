/** Path-diagnostic job and MTR trace shapes. */

export interface DiagnosticJob {
  readonly id: number
  readonly requested_by: string
  readonly target_id: number | null
  readonly worker_id: number
  readonly tool_type: 'mtr' | 'pmtud' | 'tcp_probe' | 'dns_trace'
  readonly params_json: Record<string, unknown>
  readonly status: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled'
  readonly created_at: string
  readonly started_at: string | null
  readonly finished_at: string | null
  readonly output_summary: Record<string, unknown> | null
  readonly triggered_by: string
  readonly incident_id: number | null
  readonly error_detail: string | null
}

export interface TraceHop {
  readonly hop_num: number
  readonly hop_ip: string | null
  readonly hop_ip_alt: readonly string[] | null
  readonly hop_hostname: string | null
  readonly asn: number | null
  readonly as_org: string | null
  readonly sent_count: number
  readonly recv_count: number
  readonly loss_pct: number
  readonly rtt_min_us: number | null
  readonly rtt_avg_us: number | null
  readonly rtt_max_us: number | null
  readonly jitter_us: number | null
  readonly last_rtt_us: number | null
  readonly probable_rate_limit: boolean
  readonly statuses: readonly string[] | null
}

export interface TraceRun {
  readonly id: number
  readonly target_id: number | null
  readonly worker_id: number
  readonly started_at: string
  readonly finished_at: string | null
  readonly mode: string
  readonly probe_impl: string
  readonly dest_port: number | null
  readonly max_hops: number
  readonly packet_size: number
  readonly df_flag: boolean
  readonly probes_per_hop: number
  readonly path_hash: string | null
  readonly status: string
  readonly error_detail: string | null
  readonly hops: readonly TraceHop[]
}

export interface StartedDiagnostic {
  readonly job_id: number
  readonly status: string
}
