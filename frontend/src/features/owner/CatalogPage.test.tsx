// F3-EXT #91/R1: CatalogPage menyediakan pilihan stock_mode pada form
// create/edit; aktivasi tanpa mode valid dicegah UI (backend tetap otoritas).
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'

vi.mock('@/auth/store', () => ({
  getAuthState: () => ({ user: 'owner', role: 'owner' }),
}))

vi.mock('@/features/f3/api', () => ({
  listCatalog: vi.fn(),
  listCategories: vi.fn(),
  addCatalog: vi.fn(),
  updateCatalog: vi.fn(),
  listPackageComposition: vi.fn(),
}))

import { CatalogPage } from './CatalogPage'
import { listCatalog, listCategories, addCatalog, updateCatalog, listPackageComposition } from '@/features/f3/api'

const mockedList = vi.mocked(listCatalog)
const mockedCats = vi.mocked(listCategories)
const mockedAdd = vi.mocked(addCatalog)
const mockedUpdate = vi.mocked(updateCatalog)
const mockedComp = vi.mocked(listPackageComposition)

const PRODUCTS = [
  { id: 5, name: 'Stok Gabungan Dimsum', price: 0, type: 'eceran', unit: 'buah', branch_id: 'PLAJU', is_active: 1, stock_mode: 'independent', is_internal: 1, category_id: null },
  { id: 20, name: 'Paket Draft', price: 24000, type: 'paket', unit: 'pcs', branch_id: 'PLAJU', is_active: 0, stock_mode: null, is_internal: 0, category_id: 1 },
  { id: 21, name: 'Es Teh', price: 5000, type: 'eceran', unit: 'gelas', branch_id: 'PLAJU', is_active: 1, stock_mode: 'untracked', is_internal: 0, category_id: 2 },
]

function renderPage() {
  return render(<MemoryRouter initialEntries={['/catalog']}><CatalogPage /></MemoryRouter>)
}

describe('CatalogPage stock_mode (F3-EXT #91)', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    window.sessionStorage.clear()
    mockedList.mockResolvedValue({ ok: true, catalog: PRODUCTS } as never)
    mockedCats.mockResolvedValue({ ok: true, categories: [{ id: 1, name: 'Dimsum', is_active: 1 }, { id: 2, name: 'Lainnya', is_active: 1 }] } as never)
    mockedComp.mockResolvedValue({ ok: true, package_composition: [] } as never)
    mockedAdd.mockResolvedValue({ ok: true, id: 99 } as never)
    mockedUpdate.mockResolvedValue({ ok: true } as never)
  })

  it('shows all three stock_mode choices on create form without a default', async () => {
    renderPage()
    const select = await screen.findByTestId('catalog-stock-mode')
    const labels = Array.from(select.querySelectorAll('option')).map((o) => o.textContent)
    expect(labels).toContain('Independent — saldo stok sendiri')
    expect(labels).toContain('Shared Pool — stok komponen bersama')
    expect(labels).toContain('Untracked — tidak menghasilkan stock_movement')
    expect((select as HTMLSelectElement).value).toBe('')
    const catSelect = await screen.findByTestId('catalog-category')
    const catLabels = Array.from(catSelect.querySelectorAll('option')).map((o) => o.textContent)
    expect(catLabels).toContain('Dimsum')
    expect(catLabels).toContain('Lainnya')
    expect((catSelect as HTMLSelectElement).value).toBe('')
  })

  it('blocks create without category at UI level', async () => {
    renderPage()
    await screen.findByTestId('catalog-category')
    fireEvent.change(screen.getByTestId('catalog-name'), { target: { value: 'Produk Baru' } })
    fireEvent.change(screen.getByTestId('catalog-price'), { target: { value: '3000' } })
    fireEvent.change(screen.getByTestId('catalog-stock-mode'), { target: { value: 'untracked' } })
    fireEvent.click(screen.getByRole('button', { name: /Tambah Produk/ }))
    await screen.findByText(/Pilih kategori aktif untuk produk baru/)
    expect(mockedAdd).not.toHaveBeenCalled()
  })

  it('blocks active eceran create without stock_mode at UI level', async () => {
    renderPage()
    await screen.findByTestId('catalog-stock-mode')
    fireEvent.change(screen.getByTestId('catalog-name'), { target: { value: 'Produk Baru' } })
    fireEvent.change(screen.getByTestId('catalog-price'), { target: { value: '3000' } })
    fireEvent.change(screen.getByTestId('catalog-category'), { target: { value: '2' } })
    fireEvent.click(screen.getByRole('button', { name: /Tambah Produk/ }))
    await screen.findByText(/Pilih stock_mode untuk produk aktif/)
    expect(mockedAdd).not.toHaveBeenCalled()
  })

  it('sends chosen stock_mode and category on create', async () => {
    renderPage()
    await screen.findByTestId('catalog-stock-mode')
    fireEvent.change(screen.getByTestId('catalog-name'), { target: { value: 'Produk Baru' } })
    fireEvent.change(screen.getByTestId('catalog-price'), { target: { value: '3000' } })
    fireEvent.change(screen.getByTestId('catalog-stock-mode'), { target: { value: 'untracked' } })
    fireEvent.change(screen.getByTestId('catalog-category'), { target: { value: '2' } })
    fireEvent.click(screen.getByRole('button', { name: /Tambah Produk/ }))
    await waitFor(() => expect(mockedAdd).toHaveBeenCalledTimes(1))
    expect(mockedAdd.mock.calls[0][0]).toMatchObject({ name: 'Produk Baru', stock_mode: 'untracked', category_id: 2 })
  })

  it('draft NULL-mode product remains editable; activation without mode is blocked at UI', async () => {
    renderPage()
    await screen.findByText('Paket Draft')
    const editButtons = screen.getAllByRole('button', { name: /Edit/ })
    fireEvent.click(editButtons.find((b) => b.closest('tr')?.textContent?.includes('Paket Draft')) as HTMLElement)
    await screen.findByTestId('catalog-edit-stock-mode')
    fireEvent.change(screen.getByLabelText('Aktif'), { target: { value: '1' } })
    fireEvent.click(screen.getByRole('button', { name: /Simpan Perubahan/ }))
    await screen.findByText(/Pilih stock_mode valid sebelum mengaktifkan/)
    expect(mockedUpdate).not.toHaveBeenCalled()
  })
})
