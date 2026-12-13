import { X } from 'lucide-react'
import type { MouseEvent, ReactNode } from 'react'
import { useEffect, useId, useRef } from 'react'

export interface DialogProps {
  open: boolean
  title: string
  onClose: () => void
  children: ReactNode
  /** Usually the action buttons, shown along the bottom edge. */
  footer?: ReactNode
  /** Wider dialogs for the import preview and the host detail. */
  size?: 'md' | 'lg' | 'xl'
}

const WIDTH: Record<NonNullable<DialogProps['size']>, string> = {
  md: 'max-w-md',
  lg: 'max-w-2xl',
  xl: 'max-w-5xl',
}

/**
 * A modal dialog built on the native `<dialog>` element, so the browser supplies the focus trap,
 * the inert background and the Escape handling instead of us re-implementing them.
 *
 * The `open` prop stays the single source of truth: Escape is intercepted and reported through
 * `onClose` rather than letting the element close itself.
 */
export function Dialog({ open, title, onClose, children, footer, size = 'md' }: DialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const titleId = useId()

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) {
      return
    }

    if (open && !dialog.open) {
      dialog.showModal()
    } else if (!open && dialog.open) {
      dialog.close()
    }
  }, [open])

  useEffect(() => {
    const dialog = dialogRef.current
    if (!dialog) {
      return
    }

    const handleCancel = (event: Event) => {
      event.preventDefault()
      onClose()
    }

    dialog.addEventListener('cancel', handleCancel)
    return () => {
      dialog.removeEventListener('cancel', handleCancel)
    }
  }, [onClose])

  const handleClick = (event: MouseEvent<HTMLDialogElement>) => {
    // A click that reaches the dialog itself landed on the backdrop, not on its contents.
    if (event.target === dialogRef.current) {
      onClose()
    }
  }

  // A closed dialog has no content: keeping the panels mounted would start their queries and file
  // watchers for a screen nobody is looking at.
  if (!open) {
    return null
  }

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      onClick={handleClick}
      className={`m-auto max-h-[90vh] w-full ${WIDTH[size]} overflow-hidden rounded-card border border-border bg-surface p-0 text-ink shadow-card backdrop:bg-ink/40`}
    >
      <div className="flex max-h-[90vh] flex-col">
        <div className="flex shrink-0 items-start justify-between gap-3 border-b border-border px-4 py-3">
          <h2 id={titleId} className="text-section-title">
            {title}
          </h2>
          <button
            type="button"
            className="rounded-control p-1 text-muted hover:bg-background hover:text-ink"
            onClick={onClose}
            aria-label="Close"
          >
            <X aria-hidden="true" className="size-[18px]" />
          </button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto px-4 py-3">{children}</div>
        {footer ? (
          <div className="flex shrink-0 justify-end gap-2 border-t border-border px-4 py-3">
            {footer}
          </div>
        ) : null}
      </div>
    </dialog>
  )
}
