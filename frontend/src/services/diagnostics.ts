/** Path-diagnostic endpoints. */

import { request } from './api'
import type { DiagnosticJob, StartedDiagnostic, TraceRun } from '@/types/diagnostics'

export function startMtr(targetId: number): Promise<StartedDiagnostic> {
  return request<StartedDiagnostic>('/api/diagnostics/traces', {
    method: 'POST',
    body: JSON.stringify({ target_id: targetId, mode: 'icmp' }),
  })
}

export function startPmtud(targetId: number): Promise<StartedDiagnostic> {
  return request<StartedDiagnostic>('/api/diagnostics/pmtud', {
    method: 'POST',
    body: JSON.stringify({ target_id: targetId }),
  })
}

export function startTcpTiming(targetId: number, port: number): Promise<StartedDiagnostic> {
  return request<StartedDiagnostic>('/api/diagnostics/tcp', {
    method: 'POST',
    body: JSON.stringify({ target_id: targetId, port }),
  })
}

export function fetchDiagnosticJob(id: number): Promise<DiagnosticJob> {
  return request<DiagnosticJob>(`/api/diagnostics/jobs/${String(id)}`)
}

export function fetchTraceRun(targetId: number, runId: number): Promise<TraceRun> {
  return request<TraceRun>(`/api/targets/${String(targetId)}/traces/${String(runId)}`)
}
