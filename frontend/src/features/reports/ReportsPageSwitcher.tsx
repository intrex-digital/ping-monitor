import type { KeyboardEvent } from 'react'

export type ReportsView = 'build' | 'scheduled'

const buttonClass = (active: boolean) =>
  `inline-flex min-h-9 items-center justify-center rounded-control px-3 text-body font-medium transition-colors ${
    active ? 'bg-primary text-on-primary' : 'text-muted hover:bg-background hover:text-ink'
  }`

export function ReportsPageSwitcher({
  view,
  onView,
}: {
  view: ReportsView
  onView: (view: ReportsView) => void
}) {
  function handleKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return
    event.preventDefault()
    const nextView = view === 'build' ? 'scheduled' : 'build'
    onView(nextView)
    const buttons =
      event.currentTarget.parentElement?.querySelectorAll<HTMLButtonElement>('[role="tab"]')
    buttons?.[nextView === 'build' ? 0 : 1]?.focus()
  }

  return (
    <div
      role="tablist"
      aria-label="SLA report pages"
      className="inline-flex w-fit rounded-control border border-border bg-surface p-1"
    >
      <button
        type="button"
        role="tab"
        aria-selected={view === 'build'}
        tabIndex={view === 'build' ? 0 : -1}
        className={buttonClass(view === 'build')}
        onClick={() => onView('build')}
        onKeyDown={handleKeyDown}
      >
        Build report
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={view === 'scheduled'}
        tabIndex={view === 'scheduled' ? 0 : -1}
        className={buttonClass(view === 'scheduled')}
        onClick={() => onView('scheduled')}
        onKeyDown={handleKeyDown}
      >
        Scheduled delivery
      </button>
    </div>
  )
}
