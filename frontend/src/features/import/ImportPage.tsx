import { useState } from 'react'
import type { ChangeEvent } from 'react'
import { Link } from 'react-router-dom'

import { Badge, Button } from '@/components'
import { SAMPLE_FILE_URL } from '@/services/hosts'
import type { ImportRow, ImportStatus } from '@/types/host'

import { usePreviewImport, useRunImport } from './useImport'

const TONE: Record<ImportStatus, 'up' | 'warning' | 'down'> = {
  valid: 'up',
  duplicate: 'warning',
  invalid: 'down',
}

const LABEL: Record<ImportStatus, string> = {
  valid: 'Will be added',
  duplicate: 'Duplicate',
  invalid: 'Invalid',
}

export function ImportPage() {
  const [file, setFile] = useState<File | null>(null)
  const preview = usePreviewImport()
  const importHosts = useRunImport()

  function chooseFile(event: ChangeEvent<HTMLInputElement>) {
    const chosen = event.target.files?.[0] ?? null
    setFile(chosen)
    preview.reset()
    importHosts.reset()

    if (chosen !== null) {
      preview.mutate(chosen)
    }
  }

  const rows: readonly ImportRow[] = preview.data?.rows ?? []

  return (
    <div className="flex max-w-4xl flex-col gap-4">
      <p className="text-body text-muted">
        Choose a CSV or TSV file with the columns <span className="font-mono">name,address</span>,
        and optionally <span className="font-mono">group,notes</span>. Nothing is added until you
        confirm.
      </p>

      <div className="flex flex-wrap items-end gap-3">
        <div className="flex flex-col gap-1">
          <label htmlFor="import-file" className="text-label font-medium text-ink">
            File
          </label>
          <input
            id="import-file"
            type="file"
            accept=".csv,.tsv,text/csv,text/tab-separated-values"
            onChange={chooseFile}
            className="text-body"
          />
        </div>
        <a
          href={SAMPLE_FILE_URL}
          className="text-body text-primary underline-offset-2 hover:underline"
          download
        >
          Download a sample file
        </a>
      </div>

      {preview.isPending ? <p className="text-body text-muted">Reading the file…</p> : null}

      {preview.isError ? (
        <p className="text-body text-status-down">
          {preview.error instanceof Error ? preview.error.message : 'Could not read the file.'}
        </p>
      ) : null}

      {preview.data ? (
        <>
          <div className="flex flex-wrap items-center gap-3">
            <Badge tone="up">{preview.data.valid_count} will be added</Badge>
            <Badge tone="warning">{preview.data.duplicate_count} duplicate</Badge>
            <Badge tone="down">{preview.data.invalid_count} invalid</Badge>
            <span className="text-label text-muted">
              read as {preview.data.encoding}, {preview.data.delimiter === '\t' ? 'tab' : 'comma'}{' '}
              separated
            </span>
          </div>

          <div className="overflow-x-auto rounded-card border border-border bg-surface">
            <table className="w-full border-collapse text-body">
              <thead>
                <tr>
                  {['Line', 'Name', 'Address', 'Result'].map((heading) => (
                    <th
                      key={heading}
                      scope="col"
                      className="sticky top-0 z-10 bg-surface px-3 text-left text-label font-medium text-muted"
                    >
                      {heading}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.line} className="h-11 border-b border-border last:border-0">
                    <td className="px-3 tabular-nums text-muted">{row.line}</td>
                    <td className="px-3">{row.name || '—'}</td>
                    <td className="px-3 font-mono">{row.address || '—'}</td>
                    <td className="px-3">
                      <div className="flex items-center gap-2">
                        <Badge tone={TONE[row.status]}>{LABEL[row.status]}</Badge>
                        {row.reason ? (
                          <span className="text-label text-muted">{row.reason}</span>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="flex items-center gap-3">
            <Button
              isLoading={importHosts.isPending}
              disabled={preview.data.valid_count === 0}
              onClick={() => file && importHosts.mutate(file)}
            >
              Add {preview.data.valid_count} host{preview.data.valid_count === 1 ? '' : 's'}
            </Button>
            <Link to="/hosts" className="text-body text-primary underline-offset-2 hover:underline">
              Back to hosts
            </Link>
          </div>
        </>
      ) : null}

      {importHosts.data ? (
        <p className="text-body text-status-up">
          Added {importHosts.data.imported} host{importHosts.data.imported === 1 ? '' : 's'}.
          {importHosts.data.duplicates > 0
            ? ` ${String(importHosts.data.duplicates)} duplicate row(s) skipped.`
            : ''}
          {importHosts.data.invalid > 0
            ? ` ${String(importHosts.data.invalid)} invalid row(s) skipped.`
            : ''}
        </p>
      ) : null}

      {importHosts.isError ? (
        <p className="text-body text-status-down">
          {importHosts.error instanceof Error
            ? importHosts.error.message
            : 'Could not import the file.'}
        </p>
      ) : null}
    </div>
  )
}
