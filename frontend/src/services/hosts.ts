/** The host endpoints. Nothing here renders; the feature hooks wrap these. */

import { request } from './api'
import type { Host, HostInput, ImportPreview, ImportResult } from '@/types/host'

export function fetchHosts(): Promise<Host[]> {
  return request<Host[]>('/api/hosts')
}

export function createHost(input: HostInput): Promise<Host> {
  return request<Host>('/api/hosts', { method: 'POST', body: JSON.stringify(input) })
}

export function updateHost(id: number, input: Partial<HostInput>): Promise<Host> {
  return request<Host>(`/api/hosts/${String(id)}`, {
    method: 'PATCH',
    body: JSON.stringify(input),
  })
}

export function deleteHost(id: number): Promise<void> {
  return request<void>(`/api/hosts/${String(id)}`, { method: 'DELETE' })
}

function upload<T>(path: string, file: File): Promise<T> {
  const body = new FormData()
  body.append('file', file)

  // No Content-Type header: the browser has to set the multipart boundary itself.
  return request<T>(path, { method: 'POST', body, headers: {} })
}

export function previewImport(file: File): Promise<ImportPreview> {
  return upload<ImportPreview>('/api/hosts/import/preview', file)
}

export function runImport(file: File): Promise<ImportResult> {
  return upload<ImportResult>('/api/hosts/import', file)
}

export const SAMPLE_FILE_URL = '/api/hosts/import/sample'
