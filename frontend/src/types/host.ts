/** The shapes the host API returns. */

export interface Host {
  readonly id: number
  readonly name: string
  readonly address: string
  readonly group_name: string | null
  readonly notes: string | null
  readonly enabled: boolean
  readonly created_at: string
  readonly updated_at: string
}

export interface HostInput {
  name: string
  address: string
  group_name?: string | null
  notes?: string | null
  enabled?: boolean
}

export type ImportStatus = 'valid' | 'duplicate' | 'invalid'

export interface ImportRow {
  readonly line: number
  readonly name: string
  readonly address: string
  readonly group_name: string | null
  readonly notes: string | null
  readonly status: ImportStatus
  readonly reason: string | null
}

export interface ImportPreview {
  readonly rows: readonly ImportRow[]
  readonly encoding: string
  readonly delimiter: string
  readonly had_header: boolean
  readonly valid_count: number
  readonly duplicate_count: number
  readonly invalid_count: number
}

export interface ImportResult {
  readonly imported: number
  readonly duplicates: number
  readonly invalid: number
}
