import { request, requestBlob } from './api'
import type { TargetInput } from '@/types/target'

export interface InventoryGroup {
  id: number
  name: string
  parent_group_id: number | null
  site_id: number | null
  description: string | null
}

export interface InventorySite {
  id: number
  name: string
  parent_site_id: number | null
  description: string | null
}

export interface GroupMembership {
  target_id: number
  group_id: number
}

export interface BulkTargetsResult {
  operation: string
  affected: number
  target_ids: number[]
}

export type InventoryBulkRequest =
  | { operation: 'pause' | 'resume' | 'delete'; target_ids: number[] }
  | { operation: 'add_group' | 'remove_group'; target_ids: number[]; group_id: number }
  | { operation: 'assign_site'; target_ids: number[]; site_id: number | null }

export function fetchGroups(): Promise<InventoryGroup[]> {
  return request('/api/inventory/groups')
}

export function fetchSites(): Promise<InventorySite[]> {
  return request('/api/inventory/sites')
}

export function fetchMemberships(): Promise<GroupMembership[]> {
  return request('/api/inventory/memberships')
}

export function createGroup(input: {
  name: string
  parent_group_id: number | null
}): Promise<InventoryGroup> {
  return request('/api/inventory/groups', { method: 'POST', body: JSON.stringify(input) })
}

export function updateGroup(
  id: number,
  input: { name: string; parent_group_id: number | null; description: string | null },
): Promise<InventoryGroup> {
  return request(`/api/inventory/groups/${String(id)}`, {
    method: 'PATCH',
    body: JSON.stringify(input),
  })
}

export function replaceGroupTargets(id: number, target_ids: number[]): Promise<void> {
  return request(`/api/inventory/groups/${String(id)}/targets`, {
    method: 'PUT',
    body: JSON.stringify({ target_ids }),
  })
}

export function deleteGroup(id: number): Promise<void> {
  return request(`/api/inventory/groups/${String(id)}`, { method: 'DELETE' })
}

export function createSite(input: {
  name: string
  parent_site_id: number | null
}): Promise<InventorySite> {
  return request('/api/inventory/sites', { method: 'POST', body: JSON.stringify(input) })
}

export function updateSite(
  id: number,
  input: { name: string; parent_site_id: number | null; description: string | null },
): Promise<InventorySite> {
  return request(`/api/inventory/sites/${String(id)}`, {
    method: 'PATCH',
    body: JSON.stringify(input),
  })
}

export function replaceSiteGroups(id: number, group_ids: number[]): Promise<void> {
  return request(`/api/inventory/sites/${String(id)}/groups`, {
    method: 'PUT',
    body: JSON.stringify({ group_ids }),
  })
}

export function deleteSite(id: number): Promise<void> {
  return request(`/api/inventory/sites/${String(id)}`, { method: 'DELETE' })
}

export function bulkTargets(input: InventoryBulkRequest): Promise<BulkTargetsResult> {
  return request('/api/targets/bulk', { method: 'POST', body: JSON.stringify(input) })
}

export function bulkCreateTargets(targets: TargetInput[]): Promise<BulkTargetsResult> {
  return request('/api/targets/bulk', {
    method: 'POST',
    body: JSON.stringify({ operation: 'create', targets }),
  })
}

export async function downloadTargetExport(): Promise<Blob> {
  return requestBlob('/api/targets/export.pdf')
}
