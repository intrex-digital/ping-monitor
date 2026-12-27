import { request } from './api'

export interface RemoteProbe {
  id: number
  name: string
  region_or_site: string | null
  source_ip: string | null
  status: string
  transport: string
  stale_after_seconds: number
  last_heartbeat_at: string | null
  assigned_target_ids: number[]
  stale: boolean
}

export interface RemoteProbeEnrollment extends RemoteProbe {
  enrollment_token: string
}

export interface TopologyNode {
  id: number
  target_id: number
  label: string
  layout_x: number
  layout_y: number
  health_state: string
  last_seen_at: string | null
}

export interface TopologyEdge {
  id: number
  source_target_id: number
  target_target_id: number
  kind: string
}

export interface Topology {
  nodes: TopologyNode[]
  edges: TopologyEdge[]
}

export function fetchRemoteProbes(): Promise<RemoteProbe[]> {
  return request('/api/phase9/probes')
}

export function enrollRemoteProbe(input: {
  name: string
  region_or_site: string | null
  stale_after_seconds: number
  target_ids: number[]
  source_ip: string | null
}): Promise<RemoteProbeEnrollment & { assigned_target_ids: number[] }> {
  return request('/api/phase9/probes/enroll', {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

export function revokeRemoteProbe(id: number): Promise<void> {
  return request(`/api/phase9/probes/${String(id)}/revoke`, { method: 'POST' })
}

export function fetchTopology(): Promise<Topology> {
  return request('/api/phase9/topology')
}

export function saveTopologyNode(input: {
  target_id: number
  label: string
  layout_x: number
  layout_y: number
}): Promise<TopologyNode> {
  return request('/api/phase9/topology/nodes', {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

export function saveTopologyEdge(input: {
  source_target_id: number
  target_target_id: number
  kind: string
}): Promise<TopologyEdge> {
  return request('/api/phase9/topology/edges', {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

export function deleteTopologyEdge(id: number): Promise<void> {
  return request(`/api/phase9/topology/edges/${String(id)}`, { method: 'DELETE' })
}

export function fetchAffectedSubtree(targetId: number): Promise<number[]> {
  return request(`/api/phase9/topology/${String(targetId)}/affected`)
}
