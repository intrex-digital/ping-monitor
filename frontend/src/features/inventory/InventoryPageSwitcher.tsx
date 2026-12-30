import { NavLink } from 'react-router-dom'

const linkClass = (active: boolean) =>
  `inline-flex min-h-9 items-center justify-center rounded-control px-3 text-body font-medium transition-colors ${
    active ? 'bg-primary text-on-primary' : 'text-muted hover:bg-background hover:text-ink'
  }`

export function InventoryPageSwitcher() {
  return (
    <nav
      aria-label="Groups and sites pages"
      className="inline-flex w-fit rounded-control border border-border bg-surface p-1"
    >
      <NavLink to="/inventory" end className={({ isActive }) => linkClass(isActive)}>
        Manage groups &amp; sites
      </NavLink>
      <NavLink to="/inventory/view" className={({ isActive }) => linkClass(isActive)}>
        Site view
      </NavLink>
    </nav>
  )
}
