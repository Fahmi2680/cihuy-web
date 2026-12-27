import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import type { InitialInventoryResponse, InitialInventoryStatus } from '@/features/f3/api'

vi.mock('@/features/f3/api', () => ({
  recordInitialInventory: vi.fn(),
}))

import { recordInitialInventory } from '@/features/f3/api'
import { InitialInventoryModal } from './InitialInventoryModal'

const mockedRecord = vi.mocked(recordInitialInventory)

function status(overrides: Partial<InitialInventoryStatus> = {}): InitialInventoryStatus {
  return {
    origin_initialized: true,
    recorded: false,
    eligible: true,
    recorded_at: null,
    recorded_by: null,
    reason: null,
    operation_id: null,
    item_count: 0,
    total_quantity: 0,
    items: [],
    products: [{ catalog_id: 5, name: 'Stok Gabungan Dimsum', unit: 'buah', is_internal: true }],
    unavailable_reason: null,
    ...overrides,
  }
}

describe('InitialInventoryModal', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('renders product names and units without asking for product IDs', () => {
    render(<InitialInventoryModal initial={status()} onClose={() => {}} onSuccess={() => {}} />)
    expect(screen.getByRole('heading', { name: 'Catat Saldo Awal' })).toBeInTheDocument()
    expect(screen.getByLabelText(/Stok Gabungan Dimsum.*buah/)).toBeInTheDocument()
    expect(screen.queryByLabelText(/catalog|id produk/i)).not.toBeInTheDocument()
    expect(screen.getByTestId('initial-qty-5')).toHaveValue('0')
    expect(screen.getByRole('button', { name: 'Batal' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Simpan Saldo Awal' })).toBeInTheDocument()
  })

  it('uses the Indonesian label when no independent products are available', () => {
    render(
      <InitialInventoryModal
        initial={status({ products: [], eligible: false })}
        onClose={() => {}}
        onSuccess={() => {}}
      />,
    )
    expect(
      screen.getByText(/Tidak ada produk Stok Mandiri aktif untuk dicatat\./),
    ).toBeInTheDocument()
    expect(
      (screen.getByRole('button', { name: 'Simpan Saldo Awal' }) as HTMLButtonElement)
        .disabled,
    ).toBe(true)
  })

  it("rejects negative and fractional input before review", () => {
    render(<InitialInventoryModal initial={status()} onClose={() => {}} onSuccess={() => {}} />)
    const input = screen.getByTestId('initial-qty-5')
    for (const bad of ['-1', '1.5', 'abc', '1000001']) {
      fireEvent.change(input, { target: { value: bad } })
      fireEvent.click(screen.getByRole('button', { name: 'Simpan Saldo Awal' }))
      expect(screen.getByRole('alert')).toHaveTextContent(/bilangan bulat 0–1000000/)
      expect(screen.queryByRole('heading', { name: 'Konfirmasi Saldo Awal' })).not.toBeInTheDocument()
    }
    expect(mockedRecord).not.toHaveBeenCalled()
  })

  it('shows summary and confirmation before saving one-time balance', async () => {
    const result: InitialInventoryResponse = {
      ok: true,
      duplicate: false,
      initial_balance: status({
        recorded: true, eligible: false, recorded_by: 'owner', total_quantity: 100,
        recorded_at: '2026-12-22 10:00:00', reason: 'Saldo awal inventori', operation_id: 'op-1',
      }),
    }
    mockedRecord.mockResolvedValue(result)
    const onSuccess = vi.fn()
    render(<InitialInventoryModal initial={status()} onClose={() => {}} onSuccess={onSuccess} />)
    fireEvent.change(screen.getByTestId('initial-qty-5'), { target: { value: '100' } })
    fireEvent.click(screen.getByRole('button', { name: 'Simpan Saldo Awal' }))
    expect(screen.getByRole('heading', { name: 'Konfirmasi Saldo Awal' })).toBeInTheDocument()
    expect(screen.getByText('100 buah')).toBeInTheDocument()
    expect(mockedRecord).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Simpan Saldo Awal' }))
    await waitFor(() => expect(onSuccess).toHaveBeenCalledWith(result))
    expect(mockedRecord).toHaveBeenCalledWith({
      operation_id: expect.any(String),
      reason: 'Saldo awal inventori',
      items: [{ catalog_id: 5, quantity: 100 }],
    })
  })

  it('sends optional reason and keeps reason visible in confirmation summary', async () => {
    mockedRecord.mockResolvedValue({ ok: true, duplicate: false, initial_balance: status({ recorded: true, eligible: false }) })
    render(<InitialInventoryModal initial={status()} onClose={() => {}} onSuccess={() => {}} />)
    fireEvent.change(screen.getByTestId('initial-qty-5'), { target: { value: '5' } })
    fireEvent.change(screen.getByTestId('initial-reason'), { target: { value: 'Hitung fisik gudang' } })
    fireEvent.click(screen.getByRole('button', { name: 'Simpan Saldo Awal' }))
    expect(screen.getByText('Alasan: Hitung fisik gudang')).toBeInTheDocument()
    expect(screen.getByTestId('initial-total')).toHaveTextContent('5')
    fireEvent.click(screen.getByRole('button', { name: 'Simpan Saldo Awal' }))
    await waitFor(() => expect(mockedRecord).toHaveBeenCalledWith(expect.objectContaining({
      reason: 'Hitung fisik gudang',
    })))
  })

  it('accepts explicit zero balance and multiple products', async () => {
    const multi = status({ products: [
      { catalog_id: 5, name: 'Stok Gabungan Dimsum', unit: 'buah', is_internal: true },
      { catalog_id: 12, name: 'Bahan Uji', unit: 'pcs', is_internal: false },
    ] })
    mockedRecord.mockResolvedValue({ ok: true, duplicate: false, initial_balance: status({ recorded: true, eligible: false }) })
    render(<InitialInventoryModal initial={multi} onClose={() => {}} onSuccess={() => {}} />)
    fireEvent.change(screen.getByTestId('initial-qty-12'), { target: { value: '20' } })
    fireEvent.click(screen.getByRole('button', { name: 'Simpan Saldo Awal' }))
    expect(screen.getByText('20 pcs')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Simpan Saldo Awal' }))
    await waitFor(() => expect(mockedRecord).toHaveBeenCalledWith(expect.objectContaining({
      items: [{ catalog_id: 5, quantity: 0 }, { catalog_id: 12, quantity: 20 }],
    })))
  })

  it('does not submit twice while saving and maps conflict errors', async () => {
    let reject: (reason?: unknown) => void = () => {}
    mockedRecord.mockReturnValue(new Promise((_, r) => { reject = r }))
    render(<InitialInventoryModal initial={status()} onClose={() => {}} onSuccess={() => {}} />)
    fireEvent.click(screen.getByRole('button', { name: 'Simpan Saldo Awal' }))
    fireEvent.click(screen.getByRole('button', { name: 'Simpan Saldo Awal' }))
    await waitFor(() => expect(mockedRecord).toHaveBeenCalledTimes(1))
    const err = { type: 'UNKNOWN', message: 'conflict', status: 409, retryable: false, code: 'ALREADY_RECORDED' }
    reject(err)
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent(/sudah dicatat/))
  })
})
