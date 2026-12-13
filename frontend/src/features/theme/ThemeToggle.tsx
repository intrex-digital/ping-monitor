import { Monitor, Moon, Sun } from 'lucide-react'

import { useTheme, type ThemePreference } from '@/features/theme/themeContext'

const OPTIONS: readonly {
  value: ThemePreference
  label: string
  icon: typeof Sun
}[] = [
  { value: 'light', label: 'Light theme', icon: Sun },
  { value: 'dark', label: 'Dark theme', icon: Moon },
  { value: 'system', label: 'Use system theme', icon: Monitor },
]

/** Three explicit choices; the active one is visible without opening a menu. */
export function ThemeToggle() {
  const { preference, setPreference } = useTheme()

  return (
    <div
      role="group"
      aria-label="Color theme"
      className="inline-flex items-center gap-0.5 rounded-control border border-border bg-surface"
    >
      {OPTIONS.map((option) => {
        const Icon = option.icon
        const active = preference === option.value
        return (
          <button
            key={option.value}
            type="button"
            className={`inline-flex size-9 items-center justify-center rounded-[7px] ${
              active
                ? 'bg-primary text-on-primary'
                : 'text-muted hover:bg-background hover:text-ink'
            }`}
            aria-label={option.label}
            aria-pressed={active}
            title={option.label}
            onClick={() => setPreference(option.value)}
          >
            <Icon aria-hidden="true" className="size-[18px]" />
          </button>
        )
      })}
    </div>
  )
}
