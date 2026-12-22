import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { OwnerCorrectionsPage } from '@/features/owner/OwnerCorrectionsPage'
import { listCorrections, createCorrection } from '@/features/f3/api'
import { getTransactionDetail } from '@/api/client'
import type { Correction, TransactionDetailResponse } from '@/api/client'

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

const correctionResponse = (): Correction => ({
  id: 9,
  reference_type: 'sale',
  reference_id: 'S-1',
  reason: 'Batal uji',
  actor: 'owner',
  time: '2026-12-19T10:00:00+07:00',
  operation_id: 'op-batal',
  act_koreksi: 'batal',
  refund_method: 'Tunai',
  refund_amount: 30000,
  payload_fingerprint: null,
  items: [],
})

const detail = (options?: {
  status?: string
  items?: TransactionDetailResponse['items']
  corrections?: TransactionDetailResponse['corrections']
}): TransactionDetailResponse => ({
  ok: true,
  sale: { id: 'S-1', status: options?.status ?? 'aktif' },
  items: options?.items ?? [
    {
      catalog_id: 10,
      quantity: 3,
      historical_price: 10000,
      subtotal: 30000,
      historical_name: 'Dimsum Mentai',
    },
    {
      catalog_id: 20,
      quantity: 2,
      historical_price: 5000,
      subtotal: 10000,
      historical_name: 'Es Teh Manis',
    },
  ],
  stock_movements: [],
  corrections: options?.corrections ?? [
    {
      correction_id: 1,
      reference_type: 'sale',
      reference_id: 'S-1',
      reason: 'Retur parsial',
      actor: 'owner',
      time: '2026-12-19T09:00:00+07:00',
      refund_method: 'Tunai',
      refund_amount: 10000,
      items: [
        {
          item_id: 1,
          sale_id: 'S-1',
          catalog_id: 10,
          catalog_name: 'Dimsum Mentai',
          qty: 1,
          refund_method: 'Tunai',
          refund_amount: 10000,
          stock_movement_id: 1,
          direction: null,
        },
      ],
    },
  ],
  evidence: null,
  totals: { gross: 40000, refund_total: 10000, net: 30000, correction_count: 1 },
})

beforeEach(() => {
  vi.mocked(listCorrections).mockReset()
  vi.mocked(createCorrection).mockReset()
  vi.mocked(getTransactionDetail).mockReset()
  vi.mocked(listCorrections).mockResolvedValue({ ok: true, corrections: [] })
  vi.mocked(createCorrection).mockResolvedValue({
    ok: true,
    duplicate: false,
    correction: correctionResponse(),
  })
})

function renderPage() {
  render(
    <MemoryRouter>
      <OwnerCorrectionsPage />
    </MemoryRouter>,
  )
}

describe('OwnerCorrectionsPage — alur batal dan retur', () => {
  it('Batal transaksi tidak meminta produk manual dan menampilkan seluruh sisa produk + total refund', async () => {
    vi.mocked(getTransactionDetail).mockResolvedValue(detail())
    renderPage()
    await screen.findByLabelText('ID transaksi penjualan')
    fireEvent.change(screen.getByLabelText('Aktor koreksi'), { target: { value: 'batal' } })
    fireEvent.change(screen.getByLabelText('ID transaksi penjualan'), { target: { value: 'S-1' } })
    fireEvent.change(screen.getByLabelText('Alasan (wajib)'), { target: { value: 'Batal uji' } })
    fireEvent.change(screen.getByLabelText('operation_id (idempotency)'), { target: { value: 'op-batal' } })

    const summary = await screen.findByTestId('correction-cancel-summary')
    expect(await screen.findByText('Dimsum Mentai')).toBeVisible()
    expect(screen.getByText('Es Teh Manis')).toBeVisible()
    expect(summary).toHaveTextContent('Dimsum Mentai')
    expect(summary).toHaveTextContent('Es Teh Manis')
    expect(screen.getByText('Rp20.000')).toBeVisible()
    expect(screen.getByText('Rp10.000')).toBeVisible()
    expect(screen.getByTestId('correction-cancel-total')).toHaveTextContent('Total estimasi refund: Rp30.000')
    expect(screen.queryByLabelText('Produk item 1')).not.toBeInTheDocument()
    expect(screen.queryByText('Pilih produk')).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Simpan koreksi' }))
    await waitFor(() => expect(createCorrection).toHaveBeenCalledTimes(1))
    const body = vi.mocked(createCorrection).mock.calls[0][0]
    expect(body).toMatchObject({
      act_koreksi: 'batal',
      reference_id: 'S-1',
      refund_method: 'Tunai',
      refund_confirmed: true,
    })
    expect(body).not.toHaveProperty('items')
  })

  it('Batal transaksi menolak jika semua produk sudah diretur', async () => {
    vi.mocked(getTransactionDetail).mockResolvedValue(
      detail({
        items: [
          { catalog_id: 10, quantity: 1, historical_price: 10000, subtotal: 10000, historical_name: 'Dimsum Mentai' },
        ],
        corrections: [
          {
            correction_id: 1,
            reference_type: 'sale',
            reference_id: 'S-1',
            reason: 'Retur penuh',
            actor: 'owner',
            time: '2026-12-19T09:00:00+07:00',
            refund_method: 'Tunai',
            refund_amount: 10000,
            items: [
              {
                item_id: 1,
                sale_id: 'S-1',
                catalog_id: 10,
                catalog_name: 'Dimsum Mentai',
                qty: 1,
                refund_method: 'Tunai',
                refund_amount: 10000,
                stock_movement_id: 1,
                direction: null,
              },
            ],
          },
        ],
      }),
    )
    renderPage()
    await screen.findByLabelText('ID transaksi penjualan')
    fireEvent.change(screen.getByLabelText('Aktor koreksi'), { target: { value: 'batal' } })
    fireEvent.change(screen.getByLabelText('ID transaksi penjualan'), { target: { value: 'S-1' } })
    fireEvent.change(screen.getByLabelText('Alasan (wajib)'), { target: { value: 'Batal uji' } })
    await screen.findByText(/Semua produk transaksi sudah diretur; tidak ada sisa untuk dibatalkan/)
    fireEvent.click(screen.getByRole('button', { name: 'Simpan koreksi' }))
    expect((await screen.findAllByText(/Semua produk transaksi sudah diretur; tidak ada sisa untuk dibatalkan/)).length).toBeGreaterThan(0)
    expect(createCorrection).not.toHaveBeenCalled()
  })

  it('Retur parsial memakai dropdown nama produk, menampilkan sisa, dan membatasi qty', async () => {
    vi.mocked(getTransactionDetail).mockResolvedValue(detail())
    renderPage()
    await screen.findByLabelText('ID transaksi penjualan')
    fireEvent.change(screen.getByLabelText('ID transaksi penjualan'), { target: { value: 'S-1' } })
    fireEvent.change(screen.getByLabelText('Alasan (wajib)'), { target: { value: 'Retur uji' } })
    fireEvent.change(screen.getByLabelText('operation_id (idempotency)'), { target: { value: 'op-retur' } })

    const productSelect = screen.getByLabelText('Produk item 1')
    await waitFor(() => expect(productSelect).toBeEnabled())
    expect(productSelect).toHaveTextContent('Dimsum Mentai (sisa 2)')
    expect(productSelect).toHaveTextContent('Es Teh Manis (sisa 2)')
    fireEvent.change(productSelect, { target: { value: '20' } })
    const row = screen.getByLabelText('Produk item 1').closest('tr') as HTMLElement
    const qtyInput = row.querySelector('input[type="number"]') as HTMLInputElement
    expect(qtyInput).toHaveAttribute('max', '2')
    fireEvent.change(qtyInput, { target: { value: '3' } })
    expect(qtyInput).toBeInvalid()
    fireEvent.click(screen.getByRole('button', { name: 'Simpan koreksi' }))
    expect(createCorrection).not.toHaveBeenCalled()

    fireEvent.change(qtyInput, { target: { value: '2' } })
    expect(qtyInput).toBeValid()
    fireEvent.click(screen.getByRole('button', { name: 'Simpan koreksi' }))
    await waitFor(() => expect(createCorrection).toHaveBeenCalledTimes(1))
    expect(vi.mocked(createCorrection).mock.calls[0][0]).toMatchObject({
      act_koreksi: 'retur',
      reference_id: 'S-1',
      items: [expect.objectContaining({ catalog_id: 20, qty: 2 })],
    })
  })
})
