import { CheckCircle2, Circle, Pause, TriangleAlert, XCircle } from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import { cn } from '@/lib/cn'

export type BadgeTone = 'neutral' | 'up' | 'down' | 'warning' | 'paused'

export interface BadgeProps {
  tone?: BadgeTone
  children: ReactNode
  className?: string
}

const TONE_CLASSES: Record<BadgeTone, string> = {
  neutral: 'bg-background text-muted',
  up: 'bg-status-up-bg text-status-up',
  down: 'bg-status-down-bg text-status-down',
  warning: 'bg-status-warning-bg text-status-warning',
  paused: 'bg-status-paused-bg text-status-paused',
}

const TONE_ICONS: Record<BadgeTone, LucideIcon> = {
  neutral: Circle,
  up: CheckCircle2,
  down: XCircle,
  warning: TriangleAlert,
  paused: Pause,
}

/**
 * A status badge. The colour never carries the meaning on its own: the icon and the word are
 * always shown next to it, which is what DESIGN.md requires.
 */
export function Badge({ tone = 'neutral', children, className }: BadgeProps) {
  const Icon = TONE_ICONS[tone]

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-label font-medium',
        TONE_CLASSES[tone],
        className,
      )}
    >
      <Icon aria-hidden="true" className="size-[18px] shrink-0" />
      {children}
    </span>
  )
}
