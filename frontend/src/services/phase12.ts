import { request } from './api'

export interface HardeningStatus {
  public_status_enabled: boolean
  public_profile_firewall_explicit: boolean
  backup_enabled: boolean
  backup_interval_hours: number
  backup_retention_count: number
  log_max_bytes: number
  log_backup_count: number
}

export interface BackupRecord {
  id: number
  kind: string
  status: string
  sha256: string
  size_bytes: number
  encrypted: boolean
  verified: boolean
  file_name: string
  error_detail: string | null
  created_at: string
}

export function fetchHardening(): Promise<HardeningStatus> {
  return request('/api/phase12/hardening')
}

export function updateHardening(input: HardeningStatus): Promise<HardeningStatus> {
  return request('/api/phase12/hardening', {
    method: 'PUT',
    body: JSON.stringify(input),
  })
}

export function fetchBackups(): Promise<BackupRecord[]> {
  return request('/api/phase12/backups')
}

export function createBackup(): Promise<BackupRecord> {
  return request('/api/phase12/backups', { method: 'POST' })
}

export function restoreBackup(backupId: number): Promise<{ status: string }> {
  return request('/api/phase12/restore', {
    method: 'POST',
    body: JSON.stringify({ backup_id: backupId, confirmation: 'RESTORE' }),
  })
}
