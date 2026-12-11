import { useEffect, useState } from 'react'

/**
 * Tracks a CSS media query in React.
 *
 * The layout switches a table into cards below 768px (DESIGN.md). Doing that with CSS alone would
 * put the same host on the page twice, which is confusing for a screen reader and ambiguous for a
 * test; a media query hook renders one structure or the other. Environments without `matchMedia`
 * (a test renderer) get the wide layout.
 */
export function useMediaQuery(query: string): boolean {
  const supported = typeof window !== 'undefined' && typeof window.matchMedia === 'function'
  const [matches, setMatches] = useState(() =>
    supported ? window.matchMedia(query).matches : false,
  )

  useEffect(() => {
    if (!supported) {
      return
    }

    const list = window.matchMedia(query)
    const update = () => setMatches(list.matches)
    update()

    list.addEventListener('change', update)
    return () => {
      list.removeEventListener('change', update)
    }
  }, [query, supported])

  return matches
}

/** True below the 768px breakpoint DESIGN.md calls the card layout. */
export function useNarrowLayout(): boolean {
  return useMediaQuery('(max-width: 767px)')
}
