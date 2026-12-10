export type ClassValue = string | false | null | undefined

/**
 * Join the classes that are present. Empty values are dropped so callers can write
 * `cn('base', isActive && 'active')`.
 *
 * This does not resolve conflicting Tailwind utilities. Components expose variant and size props
 * for that, so only pass classes a component does not already set.
 */
export function cn(...values: ClassValue[]): string {
  return values.filter((value): value is string => Boolean(value)).join(' ')
}
