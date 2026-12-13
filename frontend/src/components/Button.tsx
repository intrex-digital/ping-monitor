import { Loader2 } from 'lucide-react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'

import { cn } from '@/lib/cn'

export type ButtonVariant = 'primary' | 'secondary' | 'destructive' | 'ghost'
export type ButtonSize = 'default' | 'touch'

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant
  /** `touch` uses the 44px height required on touch screens. */
  size?: ButtonSize
  /** Shows a spinner and blocks further presses without changing the button's own label. */
  isLoading?: boolean
  children: ReactNode
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary: 'bg-primary text-on-primary hover:bg-primary-hover',
  secondary: 'border border-control-border bg-surface text-ink hover:bg-background',
  destructive: 'bg-danger text-on-primary hover:bg-danger-hover',
  ghost: 'text-ink hover:bg-background',
}

const SIZE_CLASSES: Record<ButtonSize, string> = {
  default: 'h-9 px-3',
  touch: 'h-11 px-4',
}

export function Button({
  variant = 'primary',
  size = 'default',
  isLoading = false,
  className,
  disabled = false,
  type = 'button',
  children,
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type}
      className={cn(
        'inline-flex items-center justify-center gap-2 rounded-control font-medium transition-colors',
        'disabled:cursor-not-allowed disabled:opacity-60',
        VARIANT_CLASSES[variant],
        SIZE_CLASSES[size],
        className,
      )}
      disabled={disabled || isLoading}
      aria-busy={isLoading ? true : undefined}
      {...rest}
    >
      {isLoading ? <Loader2 aria-hidden="true" className="size-[18px] animate-spin" /> : null}
      {children}
    </button>
  )
}
