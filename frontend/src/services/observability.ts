import { request } from './api'

export interface SnmpProfileInput {
  target_id: number
  version: 'v2c' | 'v3'
  port: number
  interval_seconds: number
  enabled: boolean
  community?: string
  username?: string
  auth_key?: string
  privacy_key?: string
  auth_protocol?: 'none' | 'sha' | 'sha224' | 'sha256' | 'sha384' | 'sha512'
  privacy_protocol?: 'none' | 'des' | 'aes128' | 'aes192' | 'aes256'
}

export interface SnmpProfile {
  id: number
  target_id: number
  version: 'v2c' | 'v3'
  port: number
  interval_seconds: number
  enabled: boolean
  next_poll_at: string | null
  last_poll_at: string | null
  last_error: string | null
  configured: boolean
}

export interface SnmpSample {
  id: number
  target_id: number
  sampled_at: string
  uptime_ticks: number | null
  cpu_pct: number | null
  memory_pct: number | null
  temperature_c: number | null
  ups_status: string | null
  battery_pct: number | null
  interfaces_json: Record<string, unknown>[]
  unknown_oids_json: string[]
}

export interface ObservabilityTrap {
  id: number
  target_id: number | null
  source_ip: string
  normalized_oid: string
  values_json: Record<string, unknown>
  recognized: boolean
  received_at: string
}

export interface SyslogEvent {
  id: number
  target_id: number | null
  source_ip: string
  hostname: string | null
  facility: number
  severity: number
  program: string | null
  message: string
  raw_hash: string
  received_at: string
}

export interface PatternRule {
  id: number
  name: string
  source_kind: 'trap' | 'syslog'
  pattern: string
  severity: 'warning' | 'critical'
  target_id: number | null
  enabled: boolean
}

export interface PatternRuleInput {
  name: string
  source_kind: 'trap' | 'syslog'
  pattern: string
  severity: 'warning' | 'critical'
  target_id: number | null
  enabled: boolean
}

export function fetchSnmpProfiles(): Promise<SnmpProfile[]> {
  return request('/api/observability/snmp/profiles')
}

export function saveSnmpProfile(input: SnmpProfileInput): Promise<SnmpProfile> {
  return request('/api/observability/snmp/profiles', {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

export function deleteSnmpProfile(id: number): Promise<void> {
  return request(`/api/observability/snmp/profiles/${String(id)}`, { method: 'DELETE' })
}

export function fetchSnmpSamples(targetId: number): Promise<SnmpSample[]> {
  return request(`/api/observability/snmp/samples/${String(targetId)}`)
}

export function fetchTraps(): Promise<ObservabilityTrap[]> {
  return request('/api/observability/traps')
}

export function fetchSyslog(input: {
  target_id?: number
  severity?: number
  source_ip?: string
}): Promise<SyslogEvent[]> {
  const query = new URLSearchParams()
  if (input.target_id !== undefined) query.set('target_id', String(input.target_id))
  if (input.severity !== undefined) query.set('severity', String(input.severity))
  if (input.source_ip) query.set('source_ip', input.source_ip)
  const suffix = query.size > 0 ? `?${query.toString()}` : ''
  return request(`/api/observability/syslog${suffix}`)
}

export function fetchPatternRules(): Promise<PatternRule[]> {
  return request('/api/observability/patterns')
}

export function createPatternRule(input: PatternRuleInput): Promise<PatternRule> {
  return request('/api/observability/patterns', {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

export function deletePatternRule(id: number): Promise<void> {
  return request(`/api/observability/patterns/${String(id)}`, { method: 'DELETE' })
}
