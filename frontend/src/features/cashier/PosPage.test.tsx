import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { IDBFactory, IDBKeyRange } from 'fake-indexeddb'
import { MemoryRouter } from 'react-router-dom'

import { PosPage } from '@/features/cashier/PosPage'
import { deletePendingSale, listPendingSales, savePendingSale } from '@/features/f4/pendingSale'
import { computeSaleFingerprint } from '@/features/f4/saleFingerprint'
import { fetchShiftState } from '@/features/f3/activeShift'
import { getAuthState } from '@/auth/store'
import { getSaleStatus, listCatalog, submitSale, type CatalogItem, type CatalogResponse } from '@/api/client'
import type { SaleRequest, SaleResult } from '@/types/index'

vi.mock('@/api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/client')>()
  return {
    ...actual,
    listCatalog: vi.fn(),
    submitSale: vi.fn(),
    getSaleStatus: vi.fn(),
  }
})
vi.mock('@/features/f3/activeShift', () => ({ fetchShiftState: vi.fn() }))
vi.mock('@/auth/store', () => ({ getAuthState: vi.fn() }))

const OWNER = 'kasir-uat'
const PRODUCT_A: CatalogItem = {
  id: 101,
  name: 'Bahan A',
  price: 10000,
  type: 'eceran',
  unit: 'pcs',
  branch_id: 'PLAJU',
  category_id: 1,
  stock_mode: 'independent',
  is_internal: 0,
  is_active: 1,
} as CatalogItem
const PRODUCT_B: CatalogItem = {
  id: 102,
  name: 'Bahan B',
  price: 15000,
  type: 'eceran',
  unit: 'pcs',
  branch_id: 'PLAJU',
  category_id: 1,
  stock_mode: 'independent',
  is_internal: 0,
  is_active: 1,
} as CatalogItem

const receipt = (override: Partial<SaleResult> = {}): SaleResult => ({
  id: '11111111-1111-4111-8111-111111111111',
  shift_id: 7,
  seller: OWNER,
  created: '2026-12-17T10:00:00+07:00',
  payment_method: 'Tunai',
  cash_amount: 25000,
  qr_amount: 0,
  received: 25000,
  change_due: 5000,
  subtotal: 20000,
  total: 20000,
  status: 'completed',
  items: [
    {
      catalog_id: 101,
      name: 'Bahan A',
      unit: 'pcs',
      stock_mode: 'independent',
      quantity: 2,
      unit_price: 10000,
      subtotal: 20000,
    },
  ],
  ...override,
})

function catalogButton(name: string | RegExp): HTMLElement {
  return within(screen.getByLabelText('Katalog produk')).getByRole('button', { name })
}

function renderPos() {
  return render(
    <MemoryRouter>
      <PosPage />
    </MemoryRouter>,
  )
}

const pendingRecord = (key: string) => ({
  key,
  fingerprint: 'f'.repeat(64),
  owner: OWNER,
  payload: {
    key,
    shift: 7,
    items: [{ catalog_id: 101, qty: 1 }],
    payment_method: 'Tunai' as const,
    cash_amount: 10000,
    qr_amount: 0,
    received: 10000,
        confirmed: true,
        expected_total: 10000,
      } satisfies SaleRequest,
  createdAt: Date.now() - 1000,
})

const originalIndexedDB = globalThis.indexedDB
const originalIDBKeyRange = globalThis.IDBKeyRange

beforeAll(() => {
  globalThis.indexedDB = new IDBFactory()
  globalThis.IDBKeyRange = IDBKeyRange
})

afterAll(() => {
  globalThis.indexedDB = originalIndexedDB
  globalThis.IDBKeyRange = originalIDBKeyRange
})

beforeEach(async () => {
  vi.clearAllMocks()
  vi.mocked(getAuthState).mockReturnValue({
    user: OWNER,
    role: 'kasir',
    authenticated: true,
    loading: false,
  })
  vi.mocked(fetchShiftState).mockResolvedValue({
    kind: 'own',
    active: { id: 7, slot: 'Pagi', user: OWNER },
  })
  vi.mocked(listCatalog).mockResolvedValue({ ok: true, catalog: [PRODUCT_A, PRODUCT_B] } as CatalogResponse)
  vi.mocked(submitSale).mockResolvedValue({ ok: true, duplicate: false, sale: receipt() })
  vi.mocked(getSaleStatus).mockResolvedValue({ ok: true, state: 'not_recorded' })
  for (const row of await listPendingSales(OWNER)) await deletePendingSale(row.key)
})

describe('PosPage (F4-P2/P3/P4)', () => {
  it('menghitung total tunai, memanggil server, dan menampilkan struk', async () => {
    renderPos()
    await screen.findByText('Bahan A')
    fireEvent.click(catalogButton(/Bahan A/))
    fireEvent.click(catalogButton(/Bahan A/))
    fireEvent.change(screen.getByLabelText('Uang diterima'), { target: { value: '25000' } })
    fireEvent.click(screen.getByRole('button', { name: /Bayar & simpan/ }))

    await waitFor(() => expect(submitSale).toHaveBeenCalledTimes(1))
    const payload = vi.mocked(submitSale).mock.calls[0][0] as SaleRequest
    expect(payload.shift).toBe(7)
    expect(payload.items).toEqual([{ catalog_id: 101, qty: 2 }])
    expect(payload.payment_method).toBe('Tunai')
    expect(payload.cash_amount).toBe(25000)
    expect(payload.qr_amount).toBe(0)
    expect(payload.received).toBe(25000)
        expect(payload.confirmed).toBe(true)
        expect(payload.expected_total).toBe(20000)

    expect(await screen.findByText('Struk Digital')).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByText('Transaksi belum pasti')).not.toBeInTheDocument())
    expect(screen.getAllByText(/Rp20\.000/).length).toBeGreaterThanOrEqual(2)
    expect(screen.getByText(/Rp5\.000/)).toBeInTheDocument()
  })

  it('menahan checkout bila harga katalog berubah antara konfirmasi dan submit', async () => {
    renderPos()
    await screen.findByText('Bahan A')
    fireEvent.click(catalogButton(/Bahan A/))
    fireEvent.change(screen.getByLabelText('Uang diterima'), { target: { value: '20000' } })
    await waitFor(() => expect(screen.getByRole('button', { name: /Bayar & simpan/ })).toBeEnabled())

    const changed = [{ ...PRODUCT_A, price: 12000 }, PRODUCT_B]
    vi.mocked(listCatalog).mockResolvedValueOnce({ ok: true, catalog: changed } as CatalogResponse)

    fireEvent.click(screen.getByRole('button', { name: /Bayar & simpan/ }))

    await waitFor(() => expect(screen.getByText(/Harga katalog berubah/)).toBeInTheDocument())
    expect(submitSale).not.toHaveBeenCalled()
  })

  it('QRIS otomatis total dan menunggu konfirmasi merchant', async () => {
    renderPos()
    await screen.findByText('Bahan A')
    fireEvent.click(catalogButton(/Bahan A/))
    expect(within(screen.getByLabelText('Keranjang dan pembayaran')).getAllByText(/Rp10\.000/).length).toBeGreaterThan(0)
    fireEvent.click(screen.getByRole('button', { name: /QRIS/ }))
    const submit = screen.getByRole('button', { name: /Bayar & simpan/ })
    expect(submit).toBeDisabled()
    fireEvent.click(screen.getByRole('checkbox', { name: /Konfirmasi QRIS melalui merchant/ }))
    await waitFor(() => expect(screen.getByRole('button', { name: /Bayar & simpan/ })).toBeEnabled())
    fireEvent.click(screen.getByRole('button', { name: /Bayar & simpan/ }))

    await waitFor(() => expect(submitSale).toHaveBeenCalledTimes(1))
    const payload = vi.mocked(submitSale).mock.calls[0][0] as SaleRequest
    expect(payload.payment_method).toBe('QRIS')
    expect(payload.cash_amount).toBe(0)
    expect(payload.qr_amount).toBe(10000)
    expect(payload.received).toBe(10000)
    expect(payload.confirmed).toBe(true)
  })

  it('kombinasi memvalidasi QRIS < total dan tunai + QRIS >= total', async () => {
    renderPos()
    await screen.findByText('Bahan A')
    fireEvent.click(catalogButton(/Bahan A/))
    expect(within(screen.getByLabelText('Keranjang dan pembayaran')).getAllByText(/Rp10\.000/).length).toBeGreaterThan(0)
    fireEvent.click(screen.getByRole('button', { name: /Kombinasi/ }))
    fireEvent.change(screen.getByLabelText(/Nominal QRIS/), { target: { value: '4000' } })
    fireEvent.change(screen.getByLabelText(/Uang tunai/), { target: { value: '6000' } })
    fireEvent.click(screen.getByRole('checkbox', { name: /Konfirmasi QRIS melalui merchant/ }))
    await waitFor(() => expect(screen.getByRole('button', { name: /Bayar & simpan/ })).toBeEnabled())
    fireEvent.click(screen.getByRole('button', { name: /Bayar & simpan/ }))

    await waitFor(() => expect(submitSale).toHaveBeenCalledTimes(1))
    const payload = vi.mocked(submitSale).mock.calls[0][0] as SaleRequest
    expect(payload.payment_method).toBe('Kombinasi')
    expect(payload.cash_amount).toBe(6000)
    expect(payload.qr_amount).toBe(4000)
    expect(payload.received).toBe(10000)
    expect(payload.confirmed).toBe(true)
  })

  it('menahan kombinasi ketika QRIS tidak kurang dari total', async () => {
    renderPos()
    await screen.findByText('Bahan A')
    fireEvent.click(catalogButton(/Bahan A/))
    fireEvent.click(screen.getByRole('button', { name: /Kombinasi/ }))
    fireEvent.change(screen.getByLabelText(/Nominal QRIS/), { target: { value: '10000' } })
    fireEvent.change(screen.getByLabelText(/Uang tunai/), { target: { value: '5000' } })
    expect(screen.getByRole('button', { name: /Bayar & simpan/ })).toBeDisabled()
    expect(submitSale).not.toHaveBeenCalled()
  })

  it('memulihkan pending setelah remount dan tidak mengirim ulang otomatis', async () => {
    const key = '55555555-5555-4555-8555-555555555555'
    await savePendingSale(pendingRecord(key))
    vi.mocked(getSaleStatus).mockResolvedValue({ ok: true, state: 'not_recorded' })

    const first = renderPos()
    expect(await first.findByText('Transaksi belum pasti')).toBeInTheDocument()
    await first.findByText('not_recorded')
    cleanup()
    renderPos()
    expect(await screen.findByText('Transaksi belum pasti')).toBeInTheDocument()
    expect(submitSale).not.toHaveBeenCalled()
  })

  it('memblokir checkout ketika nominal tunai kurang', async () => {
    renderPos()
    await screen.findByText('Bahan A')
    fireEvent.click(catalogButton(/Bahan A/))
    fireEvent.change(screen.getByLabelText('Uang diterima'), { target: { value: '5000' } })
    expect(screen.getByRole('button', { name: /Bayar & simpan/ })).toBeDisabled()
    expect(submitSale).not.toHaveBeenCalled()
  })

  it('memulihkan pending not_recorded dengan key asli dan menghapus jurnal', async () => {
    const key = '22222222-2222-4222-8222-222222222222'
    await savePendingSale(pendingRecord(key))
    vi.mocked(getSaleStatus).mockResolvedValue({ ok: true, state: 'not_recorded' })

    renderPos()
    expect(await screen.findByText('Transaksi belum pasti')).toBeInTheDocument()
    await screen.findByText('not_recorded')
    await waitFor(() => expect(screen.getByRole('button', { name: /Kirim ulang/ })).toBeEnabled())
    fireEvent.click(screen.getByRole('button', { name: /Kirim ulang/ }))

    await waitFor(() => expect(submitSale).toHaveBeenCalledWith(expect.objectContaining({ key })))
    expect(await screen.findByText('Struk Digital')).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByText('Transaksi belum pasti')).not.toBeInTheDocument())
  })

  it('menahan pending conflict dan tidak mengirim ulang', async () => {
    const key = '33333333-3333-4333-8333-333333333333'
    await savePendingSale(pendingRecord(key))
    vi.mocked(getSaleStatus).mockResolvedValue({ ok: true, state: 'conflict' })

    renderPos()
    expect(await screen.findByText(/eskalasi ke Owner/)).toBeInTheDocument()
    expect(screen.getByText('conflict')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Selesaikan pending dulu/ })).toBeDisabled()
    expect(screen.queryByRole('button', { name: /Bayar & simpan/ })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Kirim ulang/ })).toBeDisabled()
    expect(submitSale).not.toHaveBeenCalled()
  })

  it('membuang pending setelah definitive rejection dan menampilkan error', async () => {
    const key = '44444444-4444-4444-8444-444444444444'
    await savePendingSale(pendingRecord(key))
    vi.mocked(getSaleStatus).mockResolvedValue({
      ok: true,
      state: 'definitive_rejection',
      rejection: {
        idempotency_key: key,
        fingerprint: 'f'.repeat(64),
        owner: OWNER,
        rejection_status: 'definitive_rejection',
        error_code: 'INSUFFICIENT_STOCK',
        rejected_at: '2026-12-17T10:00:00+07:00',
      },
    })

    renderPos()
    expect(await screen.findByText(/ditolak definitif/)).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByText('Transaksi belum pasti')).not.toBeInTheDocument())
    expect(submitSale).not.toHaveBeenCalled()
  })

  it('fingerprint tidak memakai key dan memasukkan field pembayaran', async () => {
    const base = {
      key: '55555555-5555-4555-8555-555555555555',
      shift: 7,
      items: [
        { catalog_id: 102, qty: 1 },
        { catalog_id: 101, qty: 2 },
      ],
      payment_method: 'Kombinasi' as const,
      cash_amount: 6000,
      qr_amount: 9000,
      received: 15000,
      confirmed: true,
    }
    const first = await computeSaleFingerprint(base, OWNER)
    const reordered = { ...base, key: '66666666-6666-4666-8666-666666666666', items: [...base.items].reverse() }
    const second = await computeSaleFingerprint(reordered, OWNER)
    expect(first).toHaveLength(64)
    expect(first).toBe(second)

    const changed = { ...base, qr_amount: 9500, received: 15500 }
    expect(await computeSaleFingerprint(changed, OWNER)).not.toBe(first)
  })
})