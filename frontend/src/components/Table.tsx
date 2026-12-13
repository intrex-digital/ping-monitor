import { ChevronDown, ChevronUp, ChevronsUpDown } from 'lucide-react'
import type { HTMLAttributes, ReactNode, TdHTMLAttributes, ThHTMLAttributes } from 'react'

import { cn } from '@/lib/cn'

export type TableAlign = 'left' | 'right'
export type SortDirection = 'asc' | 'desc'

function alignClass(align: TableAlign): string {
  return align === 'right' ? 'text-right' : 'text-left'
}

const HEADER_CELL_CLASSES = 'sticky top-0 z-10 bg-surface px-3 text-label font-medium text-muted'

export interface TableProps {
  children: ReactNode
  className?: string
}

export function Table({ children, className }: TableProps) {
  return (
    <div className="overflow-x-auto rounded-card border border-border bg-surface">
      <table className={cn('w-full border-collapse text-table', className)}>{children}</table>
    </div>
  )
}

export function TableHead({ children }: { children: ReactNode }) {
  return <thead>{children}</thead>
}

export function TableBody({ children }: { children: ReactNode }) {
  return <tbody>{children}</tbody>
}

export function TableRow({ className, children, ...rest }: HTMLAttributes<HTMLTableRowElement>) {
  return (
    <tr className={cn('h-11 border-b border-border last:border-0', className)} {...rest}>
      {children}
    </tr>
  )
}

export interface TableHeaderCellProps extends ThHTMLAttributes<HTMLTableCellElement> {
  align?: TableAlign
  children: ReactNode
}

export function TableHeaderCell({
  align = 'left',
  className,
  children,
  ...rest
}: TableHeaderCellProps) {
  return (
    <th scope="col" className={cn(HEADER_CELL_CLASSES, alignClass(align), className)} {...rest}>
      {children}
    </th>
  )
}

export interface TableSortHeaderProps {
  label: string
  /** `null` means the column is not the current sort, which reports `aria-sort="none"`. */
  direction: SortDirection | null
  onSort: () => void
  align?: TableAlign
}

/** A column header that sorts when pressed and reports the order to assistive technology. */
export function TableSortHeader({
  label,
  direction,
  onSort,
  align = 'left',
}: TableSortHeaderProps) {
  const ariaSort =
    direction === 'asc' ? 'ascending' : direction === 'desc' ? 'descending' : ('none' as const)
  const Icon = direction === 'asc' ? ChevronUp : direction === 'desc' ? ChevronDown : ChevronsUpDown

  return (
    <th scope="col" aria-sort={ariaSort} className={cn(HEADER_CELL_CLASSES, alignClass(align))}>
      <button
        type="button"
        onClick={onSort}
        className="inline-flex items-center gap-1 text-label font-medium text-muted hover:text-ink"
      >
        {label}
        <Icon aria-hidden="true" className="size-[18px] shrink-0" />
      </button>
    </th>
  )
}

export interface TableCellProps extends TdHTMLAttributes<HTMLTableCellElement> {
  align?: TableAlign
  children: ReactNode
}

export function TableCell({ align = 'left', className, children, ...rest }: TableCellProps) {
  return (
    <td
      className={cn('px-3', alignClass(align), align === 'right' && 'tabular-nums', className)}
      {...rest}
    >
      {children}
    </td>
  )
}
