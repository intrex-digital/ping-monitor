import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
  TableSortHeader,
} from './Table'

function renderTable(onSort: () => void = () => undefined) {
  return render(
    <Table>
      <TableHead>
        <TableRow>
          <TableSortHeader label="Host" direction={null} onSort={onSort} />
          <TableHeaderCell align="right">Latency</TableHeaderCell>
        </TableRow>
      </TableHead>
      <TableBody>
        <TableRow>
          <TableCell>core-1</TableCell>
          <TableCell align="right">24 ms</TableCell>
        </TableRow>
      </TableBody>
    </Table>,
  )
}

describe('Table', () => {
  it('renders headers and cells', () => {
    renderTable()

    expect(screen.getByRole('columnheader', { name: 'Latency' })).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: 'core-1' })).toBeInTheDocument()
  })

  it('sorts when a sortable header is pressed', async () => {
    const onSort = vi.fn()
    renderTable(onSort)

    await userEvent.click(screen.getByRole('button', { name: /Host/ }))

    expect(onSort).toHaveBeenCalledOnce()
  })

  it('reports the sort order to assistive technology', () => {
    const { rerender } = renderTable()
    expect(screen.getByRole('columnheader', { name: /Host/ })).toHaveAttribute('aria-sort', 'none')

    rerender(
      <Table>
        <TableHead>
          <TableRow>
            <TableSortHeader label="Host" direction="asc" onSort={() => undefined} />
          </TableRow>
        </TableHead>
      </Table>,
    )
    expect(screen.getByRole('columnheader', { name: /Host/ })).toHaveAttribute(
      'aria-sort',
      'ascending',
    )
  })

  it('aligns numeric cells and uses tabular figures', () => {
    renderTable()

    expect(screen.getByRole('cell', { name: '24 ms' })).toHaveClass('text-right', 'tabular-nums')
  })
})
