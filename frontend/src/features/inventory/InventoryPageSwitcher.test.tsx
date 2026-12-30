import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it } from 'vitest'

import { InventoryPageSwitcher } from './InventoryPageSwitcher'

function Page({ title }: { title: string }) {
  return (
    <>
      <InventoryPageSwitcher />
      <h1>{title}</h1>
    </>
  )
}

describe('InventoryPageSwitcher', () => {
  it('switches between management and site view pages', () => {
    render(
      <MemoryRouter initialEntries={['/inventory']}>
        <Routes>
          <Route path="/inventory" element={<Page title="Management" />} />
          <Route path="/inventory/view" element={<Page title="Site view" />} />
        </Routes>
      </MemoryRouter>,
    )

    expect(screen.getByRole('heading', { name: 'Management' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('link', { name: 'Site view' }))

    expect(screen.getByRole('heading', { name: 'Site view' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Site view' })).toHaveAttribute('aria-current', 'page')
  })
})
