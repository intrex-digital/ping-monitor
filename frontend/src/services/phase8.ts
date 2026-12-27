import { request } from './api'

export interface ConfigBackupProfileInput {
  target_id: number
  name: string
  protocol: 'ssh' | 'telnet'
  vendor: 'cisco_ios' | 'cisco_nxos' | 'juniper_junos' | 'generic'
  port: number
  username: string
  password: string
  host_key: string
  interval_seconds: number
  enabled: boolean
}

export interface ConfigBackupProfile {
  id: number
  target_id: number
  name: string
  protocol: string
  vendor: string
  port: number
  host_key: string | null
  interval_seconds: number
  enabled: boolean
  next_run_at: string | null
  last_run_at: string | null
  last_error: string | null
}

export interface ConfigSnapshot {
  id: number
  profile_id: number
  target_id: number
  status: string
  sha256: string
  content_hash: string
  content: string | null
  diff_from_previous: string | null
  error_detail: string | null
  captured_at: string
}

export interface ServerAgent {
  id: number
  target_id: number
  name: string
  platform: 'windows' | 'linux'
  agent_version: string
  status: string
  last_heartbeat_at: string | null
  last_error: string | null
}

export interface ServerAgentEnrollment extends ServerAgent {
  enrollment_token: string
}

export interface AgentSample {
  id: number
  agent_id: number
  target_id: number
  sampled_at: string
  cpu_pct: number | null
  memory_pct: number | null
  disk_pct: number | null
  os_name: string | null
  process_json: Record<string, unknown>
  service_json: Record<string, unknown>
}

export function fetchBackupProfiles(): Promise<ConfigBackupProfile[]> {
  return request('/api/phase8/backups')
}

export function saveBackupProfile(input: ConfigBackupProfileInput): Promise<ConfigBackupProfile> {
  return request('/api/phase8/backups', {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

export function runBackup(profileId: number): Promise<ConfigSnapshot> {
  return request(`/api/phase8/backups/${String(profileId)}/run`, { method: 'POST' })
}

export function fetchSnapshots(targetId?: number): Promise<ConfigSnapshot[]> {
  const suffix = targetId ? `?target_id=${String(targetId)}` : ''
  return request(`/api/phase8/snapshots${suffix}`)
}

export function fetchAgents(): Promise<ServerAgent[]> {
  return request('/api/phase8/agents')
}

export function enrollAgent(input: {
  target_id: number
  name: string
  platform: 'windows' | 'linux'
  agent_version: string
}): Promise<ServerAgentEnrollment> {
  return request('/api/phase8/agents/enroll', {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

export function revokeAgent(id: number): Promise<void> {
  return request(`/api/phase8/agents/${String(id)}/revoke`, { method: 'POST' })
}

export function fetchAgentSamples(id: number): Promise<AgentSample[]> {
  return request(`/api/phase8/agents/${String(id)}/samples`)
}
