import type { MouseEvent, ReactNode } from 'react'
import { useEffect, useId, useRef } from 'react'

export interface DialogProps {
  open: boolean
  title: string
  onClose: () => void
  children: ReactNode
  /** Usually the action buttons, shown along the bottom edge. */
  footer?: ReactNode
}

/**
 * A modal dialog built on the native `<dialog>` element, so the browser supplies the focus trap,
 * the inert background and the Escape handling instead of us re-implementing them.
 *
 * The `open` prop stays the single source of truth: Escape is intercepted and reported through
 * `onClose` rather than letting the element close itself.
 */
export function Dialog({ open, title, onClose, children, footer }: DialogProps) {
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

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      onClick={handleClick}
      className="w-full max-w-md rounded-card border border-border bg-surface p-0 text-ink shadow-card backdrop:bg-ink/40"
    >
      <h2 id={titleId} className="border-b border-border px-4 py-3 text-section-title">
        {title}
      </h2>
      <div className="px-4 py-3">{children}</div>
      {footer ? (
        <div className="flex justify-end gap-2 border-t border-border px-4 py-3">{footer}</div>
      ) : null}
    </dialog>
  )
}
