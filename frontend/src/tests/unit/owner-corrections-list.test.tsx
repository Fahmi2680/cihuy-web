import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { OwnerCorrectionsPage } from '@/features/owner/OwnerCorrectionsPage'
import { listCorrections, createCorrection } from '@/features/f3/api'
import { getTransactionDetail, type TransactionDetailResponse } from '@/api/client'
import type { Correction } from '@/api/client'

vi.mock('@/api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/client')>()
  return { ...actual, getTransactionDetail: vi.fn() }
})

vi.mock('@/features/f3/api', () => ({
  listCorrections: vi.fn(),
  createCorrection: vi.fn(),
}))

vi.mock('react-router-dom', async (importOriginal) => {
  const actual = await importOriginal<typeof import('react-router-dom')>()
  return {
    ...actual,
    useOutletContext: () => ({ toggleDrawer: vi.fn() }),
  }
})

const correction = (): Correction => ({
  id: 9,
  reference_type: 'sale',
  reference_id: 'TEST-CORRECTION-LONG-0001',
  reason: 'Alasan retur panjang yang harus dibatasi dua baris pada tabel.',
  actor: 'owner',
  time: '2026-12-19T10:00:00+07:00',
  operation_id: 'op-detail-001',
  act_koreksi: 'retur',
  refund_method: 'Tunai',
  refund_amount: 40000,
  payload_fingerprint: null,
  items: [
    {
      id: 1,
      sale_id: 'S-1',
      catalog_id: 0,
      catalog_name: 'Dimsum Mentai',
      qty: 2,
      refund_method: 'Tunai',
      refund_amount: 40000,
      stock_movement_id: 123,
      direction: null,
      sale_status: 'aktif',
    },
    {
      id: 2,
      sale_id: 'S-1',
      catalog_id: 7,
      catalog_name: 'Dimsum Ayam',
      qty: 1,
      refund_method: 'Penyesuaian stok',
      refund_amount: 0,
      stock_movement_id: 456,
      direction: 'masuk',
      sale_status: 'aktif',
    },
  ],
})

beforeEach(() => {
  vi.mocked(listCorrections).mockReset()
  vi.mocked(createCorrection).mockReset()
  vi.mocked(getTransactionDetail).mockReset()
  vi.mocked(listCorrections).mockResolvedValue({ ok: true, corrections: [correction()] })
  vi.mocked(createCorrection).mockResolvedValue({
    ok: true,
    duplicate: false,
    correction: correction(),
  })
})

function renderPage() {
  render(
    <MemoryRouter>
      <OwnerCorrectionsPage />
    </MemoryRouter>,
  )
}

describe('OwnerCorrectionsPage — kolom dan detail riwayat', () => {
  it('menampilkan kolom WIB, aksi, transaksi dipendekkan, alasan dua baris, refund dan Detail', async () => {
    renderPage()

    expect(await screen.findByText(/TEST-COR…0001/)).toBeVisible()
    for (const header of ['Waktu', 'Aksi', 'Transaksi', 'Alasan', 'Refund', 'Detail']) {
      expect(screen.getByRole('columnheader', { name: header })).toBeVisible()
    }
    const table = screen.getByTestId('corrections-table')
    expect(within(table).getByText('19 Des 2026, 10.00')).toBeVisible()
    expect(within(table).getByText('Retur parsial')).toBeVisible()
    expect(within(table).getByText('Tunai · Rp40.000')).toBeVisible()

    const reason = screen.getByText(
      'Alasan retur panjang yang harus dibatasi dua baris pada tabel.',
    )
    expect(reason).toHaveClass('line-clamp-2')
    expect(reason).toHaveAttribute(
      'title',
      'Alasan retur panjang yang harus dibatasi dua baris pada tabel.',
    )
    expect(screen.getByText(/TEST-COR…0001/)).toHaveAttribute(
      'title',
      'TEST-CORRECTION-LONG-0001',
    )
  })

  it('membuka modal dengan nama produk, operasi, mutasi, dan memisahkan refund dari penyesuaian stok', async () => {
    renderPage()
    await screen.findByText(/TEST-COR…0001/)
    fireEvent.click(screen.getByRole('button', { name: 'Detail' }))

    const dialog = screen.getByTestId('correction-detail-modal')
    expect(dialog).toBeVisible()
    expect(within(dialog).getByText('Detail koreksi #9')).toBeVisible()
    expect(within(dialog).getByText('op-detail-001')).toBeVisible()
    expect(within(dialog).getByText('#123, #456')).toBeVisible()
    expect(within(dialog).getByText('Sale #TEST-CORRECTION-LONG-0001')).toBeVisible()

    const refundTable = within(dialog).getByTestId('correction-detail-refund')
    expect(within(refundTable).getByText('Dimsum Mentai')).toBeVisible()
    expect(within(refundTable).queryByText('Dimsum Ayam')).not.toBeInTheDocument()
    expect(within(refundTable).getByText('Rp40.000')).toBeVisible()
    expect(within(refundTable).queryByText('Produk #0')).not.toBeInTheDocument()

    const adjustmentTable = within(dialog).getByTestId('correction-detail-adjustment')
    expect(within(adjustmentTable).getByText('Dimsum Ayam')).toBeVisible()
    expect(within(adjustmentTable).queryByText('Dimsum Mentai')).not.toBeInTheDocument()
    expect(within(adjustmentTable).getByText('masuk')).toBeVisible()
    expect(within(adjustmentTable).getByText('Rp0')).toBeVisible()

    fireEvent.click(within(dialog).getByRole('button', { name: 'Tutup modal' }))
    expect(screen.queryByTestId('correction-detail-modal')).not.toBeInTheDocument()
  })
})

const zeroSaleDetail = (): TransactionDetailResponse => ({
  ok: true,
  sale: { id: 'S-0', status: 'aktif' },
  items: [
    {
      catalog_id: 0,
      quantity: 1,
      historical_price: 20000,
      subtotal: 20000,
      historical_name: 'Dimsum Mentai',
    },
  ],
  stock_movements: [],
  corrections: [],
  evidence: null,
  totals: { gross: 20000, refund_total: 0, net: 20000, correction_count: 0 },
})

describe('OwnerCorrectionsPage — ID produk 0', () => {
  it('mempertahankan pemilihan dan pengiriman produk catalog_id 0', async () => {
    vi.mocked(getTransactionDetail).mockResolvedValue(zeroSaleDetail())
    renderPage()

    await screen.findByLabelText('ID transaksi penjualan')
    fireEvent.change(screen.getByLabelText('ID transaksi penjualan'), {
      target: { value: 'S-0' },
    })
    fireEvent.change(screen.getByLabelText('Alasan (wajib)'), {
      target: { value: 'Retur ID nol' },
    })
    fireEvent.change(screen.getByLabelText('operation_id (idempotency)'), {
      target: { value: 'op-zero' },
    })

    const productSelect = await screen.findByLabelText('Produk item 1')
    await waitFor(() => expect(productSelect).toBeEnabled())
    expect(productSelect).toHaveTextContent('Dimsum Mentai (sisa 1)')
    await waitFor(() => expect(productSelect).toHaveValue('0'))

    fireEvent.click(screen.getByRole('button', { name: 'Simpan koreksi' }))
    await waitFor(() => expect(createCorrection).toHaveBeenCalledTimes(1))
    expect(vi.mocked(createCorrection).mock.calls[0][0]).toMatchObject({
      items: [expect.objectContaining({ catalog_id: 0, qty: 1 })],
    })
  })
})
