import type { InputHTMLAttributes } from 'react'
import { useId } from 'react'

import { cn } from '@/lib/cn'

export interface InputProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'id'> {
  /** Always rendered above the field: a placeholder is not a label. */
  label: string
  /** Shown below the field, replaces the hint, and marks the field invalid. */
  error?: string
  /** Helper text shown below the field while there is no error. */
  hint?: string
  id?: string
}

export function Input({ label, error, hint, id, className, ...rest }: InputProps) {
  const generatedId = useId()
  const inputId = id ?? generatedId
  const errorId = `${inputId}-error`
  const hintId = `${inputId}-hint`

  const describedBy =
    [hint && !error ? hintId : null, error ? errorId : null].filter(Boolean).join(' ') || undefined

  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={inputId} className="text-label font-medium text-ink">
        {label}
      </label>
      <input
        id={inputId}
        className={cn(
          'h-9 rounded-control border bg-surface px-3 text-body text-ink',
          'placeholder:text-muted',
          error ? 'border-danger' : 'border-control-border',
          className,
        )}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        {...rest}
      />
      {hint && !error ? (
        <p id={hintId} className="text-label text-muted">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={errorId} className="text-label text-danger">
          {error}
        </p>
      ) : null}
    </div>
  )
}
