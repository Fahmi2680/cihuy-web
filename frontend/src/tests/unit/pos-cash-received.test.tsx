import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { PosPage } from '@/features/cashier/PosPage'
import { listCatalog } from '@/api/client'
import { fetchShiftState } from '@/features/f3/activeShift'
import { listPendingSales } from '@/features/f4/pendingSale'
import { formatCurrency } from '@/types/index'

vi.mock('@/api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/client')>()
  return {
    ...actual,
    listCatalog: vi.fn(),
    submitSale: vi.fn(),
    getSaleStatus: vi.fn(),
  }
})

vi.mock('@/features/f3/activeShift', () => ({
  fetchShiftState: vi.fn(),
}))

vi.mock('@/features/f4/pendingSale', () => ({
  listPendingSales: vi.fn(),
  savePendingSale: vi.fn(),
  deletePendingSale: vi.fn(),
}))

vi.mock('@/auth/store', () => ({
  getAuthState: () => ({ user: 'kasir', role: 'kasir' }),
}))

vi.mock('react-router-dom', async (importOriginal) => {
  const actual = await importOriginal<typeof import('react-router-dom')>()
  return {
    ...actual,
    useOutletContext: () => ({ toggleDrawer: vi.fn() }),
  }
})

const PRICE = 22000

const typeDigits = (input: HTMLElement, digits: string) => {
  fireEvent.change(input, { target: { value: '' } })
  for (let i = 1; i <= digits.length; i += 1) {
    const prefix = digits.slice(0, i - 1)
    const previousDisplay = prefix === '' ? '' : Number(prefix).toLocaleString('id-ID')
    fireEvent.change(input, { target: { value: previousDisplay + digits[i - 1] } })
  }
}

beforeEach(() => {
  vi.mocked(fetchShiftState).mockReset()
  vi.mocked(listCatalog).mockReset()
  vi.mocked(listPendingSales).mockReset()
  vi.mocked(fetchShiftState).mockResolvedValue({
    kind: 'own',
    active: { id: 1, slot: 'Pagi', user: 'kasir' },
  })
  vi.mocked(listCatalog).mockResolvedValue({
    ok: true,
    catalog: [
      {
        id: 1,
        name: 'Dimsum Mentai',
        price: PRICE,
        type: 'eceran',
        unit: 'pcs',
        branch_id: 'PLAJU',
        is_active: 1,
        is_internal: 0,
        stock_mode: 'independent',
      },
    ],
  })
  vi.mocked(listPendingSales).mockResolvedValue([])
})

async function renderPosWithProduct() {
  render(
    <MemoryRouter>
      <PosPage />
    </MemoryRouter>,
  )
  const product = await screen.findByRole('button', { name: /Dimsum Mentai/ })
  fireEvent.click(product)
  return screen.getByLabelText('Uang diterima') as HTMLInputElement
}

describe('PosPage — input Uang diterima dan kembalian', () => {
  it.each([
    ['4 digit', '2850', '2.850', 'Kurang'],
    ['5 digit', '28500', '28.500', 'Rp6.500'],
    ['6 digit', '285000', '285.000', 'Rp263.000'],
    ['9 digit', '123456789', '123.456.789', 'Rp123.434.789'],
    ['10 digit', '1234567890', '1.234.567.890', 'Rp1.234.545.890'],
  ])('menerima nominal %s dan menghitung kembalian', async (_label, digits, display, change) => {
    const input = await renderPosWithProduct()
    typeDigits(input, digits)
    await waitFor(() => expect(input).toHaveValue(display))
    if (change === 'Kurang') {
      expect(screen.getByText('Kurang')).toBeVisible()
      expect(screen.getByText('Uang diterima kurang dari total.')).toBeVisible()
      expect(screen.getByRole('button', { name: 'Bayar & simpan' })).toBeDisabled()
    } else {
      expect(screen.getByText(change)).toBeVisible()
      expect(screen.queryByText('Uang diterima kurang dari total.')).not.toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Bayar & simpan' })).not.toBeDisabled()
    }
  })

  it('menampilkan total dan kembalian dengan format Rupiah', async () => {
    const input = await renderPosWithProduct()
    typeDigits(input, '28500')
    await waitFor(() => expect(input).toHaveValue('28.500'))
    expect(screen.getAllByText(formatCurrency(PRICE)).length).toBeGreaterThan(0)
    expect(screen.getByText(formatCurrency(28500 - PRICE))).toBeVisible()
  })
})
