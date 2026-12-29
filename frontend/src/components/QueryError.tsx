import { Button } from './Button'

export interface QueryErrorProps {
  resource: string
  error: unknown
  onRetry: () => void
}

export interface QueryErrorItem extends QueryErrorProps {
  isError: boolean
}

export function QueryError({ resource, error, onRetry }: QueryErrorProps) {
  const detail = error instanceof Error ? error.message : 'Unexpected response.'

  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-2 rounded-card border border-border bg-surface p-3 text-body"
    >
      <span>
        Could not load {resource}: {detail}
      </span>
      <Button variant="secondary" onClick={onRetry}>
        Retry
      </Button>
    </div>
  )
}

export function QueryErrors({ items }: { items: readonly QueryErrorItem[] }) {
  return (
    <>
      {items
        .filter((item) => item.isError)
        .map((item) => (
          <QueryError
            key={item.resource}
            resource={item.resource}
            error={item.error}
            onRetry={item.onRetry}
          />
        ))}
    </>
  )
}
