import type { HTMLAttributes } from 'react'

import { cn } from '@/lib/cn'

export type CardProps = HTMLAttributes<HTMLDivElement>

/** A bordered surface at the 12px card radius, with the 16px padding from DESIGN.md. */
export function Card({ className, children, ...rest }: CardProps) {
  return (
    <div className={cn('rounded-card border border-border bg-surface p-4', className)} {...rest}>
      {children}
    </div>
  )
}
