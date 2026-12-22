// F3-EXT #96/#97/#100/#102: DeliveryPage picker multi-item, pending
// terfreeze sebelum submit, dan transisi recovery empat outcome.
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, waitFor, fireEvent } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'

vi.mock('@/auth/store', () => ({
  getAuthState: () => ({ user: 'kasir', role: 'kasir' }),
}))

vi.mock('@/features/f3/api', async () => {
  const actual = await vi.importActual<typeof import('@/api/client')>('@/api/client')
  return {
    receiveDelivery: vi.fn(),
    allocateDeliveryReference: vi.fn(),
    listStockMovements: vi.fn(),
    listKrmItems: vi.fn(),
    getDeliveryStatus: vi.fn(),
    getLegacyDeliveryStatus: vi.fn(),
    deliveryFingerprint: actual.deliveryFingerprint,
    canonicalDeliveryPayload: actual.canonicalDeliveryPayload,
  }
})

vi.mock('@/features/f3/activeShift', () => ({ fetchShiftState: vi.fn() }))

import { DeliveryPage } from './DeliveryPage'
import {
  receiveDelivery,
  allocateDeliveryReference,
  listStockMovements,
  listKrmItems,
  getDeliveryStatus,
  getLegacyDeliveryStatus,
} from '@/features/f3/api'
import { fetchShiftState } from '@/features/f3/activeShift'
import { deliveryFingerprint } from '@/api/client'
import { writePendingMutation, getPendingStorageKey } from '@/features/f3/pendingMutation'

const mockedReceive = vi.mocked(receiveDelivery)
const mockedAllocate = vi.mocked(allocateDeliveryReference)
const mockedMovements = vi.mocked(listStockMovements)
const mockedKrm = vi.mocked(listKrmItems)
const mockedStatus = vi.mocked(getDeliveryStatus)
const mockedLegacyStatus = vi.mocked(getLegacyDeliveryStatus)
const mockedShift = vi.mocked(fetchShiftState)

const PICKER = [
  { id: 5, name: 'Stok Gabungan Dimsum', unit: 'buah', stock_mode: 'independent', is_internal: 1 },
  { id: 9, name: 'Bahan Uji', unit: 'pcs', stock_mode: 'independent', is_internal: 0 },
]

function renderPage() {
  return render(<MemoryRouter initialEntries={['/delivery']}><DeliveryPage /></MemoryRouter>)
}

describe('DeliveryPage F3-EXT multi-item', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    window.sessionStorage.clear()
    mockedShift.mockResolvedValue({ kind: 'own', active: { id: 7, slot: 'Pagi', user: 'kasir' } } as never)
    mockedAllocate.mockImplementation(async (req: { operation_id: string }) => ({
      ok: true, ref: 'KRM-15122026-01', business_date: '2026-12-15', seq: 1, operation_id: req.operation_id,
    }) as never)
    mockedMovements.mockResolvedValue({ ok: true, stock_movement: [] } as never)
    mockedKrm.mockResolvedValue({ ok: true, catalog: PICKER } as never)
  })

  it('renders picker with internal label and submits merged frozen payload', async () => {
    let pendingAtCall: string | null = null
    mockedReceive.mockImplementation(async () => {
      pendingAtCall = window.sessionStorage.getItem(getPendingStorageKey('kasir', 'delivery'))
      return { ok: true, ref: 'KRM-15122026-01', duplicate: false, stock: 185, items: [] } as never
    })
    renderPage()
    await waitFor(() => expect(screen.getByTestId('delivery-ref')).toHaveValue('KRM-15122026-01'))
    expect(screen.getByTestId('delivery-catalog-0')).toBeInTheDocument()
    expect(screen.getByRole('option', { name: /Stok Gabungan Dimsum.*internal/ })).toBeInTheDocument()
    fireEvent.change(screen.getByTestId('delivery-catalog-0'), { target: { value: '9' } })
    fireEvent.change(screen.getByTestId('delivery-qty-0'), { target: { value: '24' } })
    fireEvent.click(screen.getByRole('button', { name: /Tambah baris produk/ }))
    fireEvent.change(screen.getByTestId('delivery-catalog-1'), { target: { value: '5' } })
    fireEvent.change(screen.getByTestId('delivery-qty-1'), { target: { value: '100' } })
    fireEvent.change(screen.getByTestId('delivery-source'), { target: { value: 'Kiriman owner' } })
    fireEvent.click(screen.getByRole('button', { name: /Terima Kiriman/ }))
    await waitFor(() => expect(mockedReceive).toHaveBeenCalledTimes(1))
    // Payload terfreeze sudah tersimpan SEBELUM request dikirim.
    expect(pendingAtCall).not.toBeNull()
    const callArg = mockedReceive.mock.calls[0][0] as never as { items: unknown[]; source?: string; operation_id: string }
    expect(callArg.items).toEqual([
      { catalog_id: 5, quantity: 100 },
      { catalog_id: 9, quantity: 24 },
    ])
    expect(callArg.source).toBe('Kiriman owner')
    const frozenPayload = (JSON.parse(pendingAtCall as string) as { payload: { operation_id: string } }).payload
    expect(callArg.operation_id).toBe(frozenPayload.operation_id)
    expect(callArg.operation_id.length).toBeGreaterThan(0)
    await screen.findByText(/Kiriman diterima/)
  })

  it('recorded mismatch retains locked pending without completion', async () => {
    const payload = {
      shift: 7, ref: 'KRM-15122026-01', operation_id: 'op-rec-001',
      items: [{ catalog_id: 5, quantity: 10 }],
    }
    writePendingMutation('kasir', { kind: 'delivery', owner: 'kasir', payload })
    mockedStatus.mockResolvedValue({
      ok: true, action: 'status', state: 'recorded', ref: 'KRM-15122026-01',
      fingerprint: '0'.repeat(64), items: [{ catalog_id: 5, quantity: 10 }],
    } as never)
    renderPage()
    await screen.findByText(/Hasil kiriman belum pasti/)
    fireEvent.click(screen.getByRole('button', { name: /Periksa status kiriman asli/ }))
    await screen.findByText(/tidak cocok dengan payload asli/)
    expect(mockedStatus).toHaveBeenCalledTimes(1)
    expect(mockedStatus).toHaveBeenCalledWith({ shift: 7, ref: payload.ref, operation_id: payload.operation_id })
    expect(screen.getByRole('button', { name: /Selesai/ })).toBeDisabled()
    expect(window.sessionStorage.getItem(getPendingStorageKey('kasir', 'delivery'))).not.toBeNull()
  })

  it('recorded match enables completion and clears pending', async () => {
    const payload = {
      shift: 7, ref: 'KRM-15122026-01', operation_id: 'op-rec-002',
      items: [{ catalog_id: 5, quantity: 10 }],
    }
    writePendingMutation('kasir', { kind: 'delivery', owner: 'kasir', payload })
    const fp = await deliveryFingerprint({
      branch_id: 'PLAJU', duty_id: 7, receiver: 'kasir', ref: payload.ref,
      source: null, note: null, items: payload.items,
    })
    mockedStatus.mockResolvedValue({
      ok: true, action: 'status', state: 'recorded', ref: payload.ref,
      fingerprint: fp, items: payload.items,
    } as never)
    renderPage()
    await screen.findByText(/Hasil kiriman belum pasti/)
    fireEvent.click(screen.getByRole('button', { name: /Periksa status kiriman asli/ }))
    await screen.findByText(/cocok persis dengan payload yang dikunci/)
    expect(screen.getByRole('radio', { name: 'Sudah tercatat di server' })).not.toBeChecked()
    expect(screen.getByRole('checkbox', { name: /Saya sudah memeriksa bukti/ })).not.toBeChecked()
    fireEvent.click(screen.getByRole('radio', { name: 'Sudah tercatat di server' }))
    fireEvent.change(screen.getByRole('radio', { name: 'Sudah tercatat di server' }), { target: { checked: true } })
    fireEvent.click(screen.getByRole('checkbox', { name: /Saya sudah memeriksa bukti/ }))
    fireEvent.change(screen.getByRole('checkbox', { name: /Saya sudah memeriksa bukti/ }), { target: { checked: true } })
    await waitFor(() => {
      expect(screen.getByRole('radio', { name: 'Sudah tercatat di server' })).toBeChecked()
      expect(screen.getByRole('checkbox', { name: /Saya sudah memeriksa bukti/ })).toBeChecked()
    })
    await waitFor(() => expect(screen.getByRole('button', { name: /Selesai/ })).toBeEnabled())
    fireEvent.click(screen.getByRole('button', { name: /Selesai/ }))
    expect(mockedStatus).toHaveBeenCalledTimes(1)
    expect(mockedStatus).toHaveBeenCalledWith({ shift: 7, ref: payload.ref, operation_id: payload.operation_id })
    await waitFor(() => expect(window.sessionStorage.getItem(getPendingStorageKey('kasir', 'delivery'))).toBeNull())
    await screen.findByText(/terkonfirmasi tercatat/)
  })

  it('unverifiable keeps pending locked with manual-resolution message and no resubmit', async () => {
    const payload = {
      shift: 7, ref: 'KRM-15122026-01', operation_id: 'op-rec-003',
      items: [{ catalog_id: 5, quantity: 10 }],
    }
    writePendingMutation('kasir', { kind: 'delivery', owner: 'kasir', payload })
    mockedStatus.mockResolvedValue({
      ok: true, action: 'status', state: 'unverifiable', ref: payload.ref,
      fingerprint: null, items: [],
    } as never)
    renderPage()
    await screen.findByText(/Hasil kiriman belum pasti/)
    fireEvent.click(screen.getByRole('button', { name: /Periksa status kiriman asli/ }))
    await screen.findByText(/tidak dapat dibuktikan/)
    expect(mockedStatus).toHaveBeenCalledTimes(1)
    expect(mockedStatus).toHaveBeenCalledWith({ shift: 7, ref: payload.ref, operation_id: payload.operation_id })
    expect(screen.getByRole('button', { name: /Selesai/ })).toBeDisabled()
    expect(screen.queryByRole('button', { name: /Kirim ulang/ })).not.toBeInTheDocument()
    expect(window.sessionStorage.getItem(getPendingStorageKey('kasir', 'delivery'))).not.toBeNull()
    expect(mockedReceive).not.toHaveBeenCalled()
  })

  it('not_recorded resubmits the identical frozen payload once', async () => {
    const payload = {
      shift: 7, ref: 'KRM-15122026-01', operation_id: 'op-rec-004',
      items: [{ catalog_id: 5, quantity: 10 }], note: 'uji',
    }
    writePendingMutation('kasir', { kind: 'delivery', owner: 'kasir', payload })
    mockedStatus.mockResolvedValue({
      ok: true, action: 'status', state: 'not_recorded', ref: payload.ref,
      fingerprint: null, items: [],
    } as never)
    mockedReceive.mockResolvedValue({ ok: true, ref: payload.ref, duplicate: false, stock: 95, items: [] } as never)
    renderPage()
    await screen.findByText(/Hasil kiriman belum pasti/)
    fireEvent.click(screen.getByRole('button', { name: /Periksa status kiriman asli/ }))
    await screen.findByText(/Belum tercatat menurut status server/)
    expect(screen.getByRole('radio', { name: 'Belum tercatat di server' })).not.toBeChecked()
    expect(screen.getByRole('checkbox', { name: /Saya sudah memeriksa bukti/ })).not.toBeChecked()
    fireEvent.click(screen.getByRole('radio', { name: 'Belum tercatat di server' }))
    fireEvent.change(screen.getByRole('radio', { name: 'Belum tercatat di server' }), { target: { checked: true } })
    fireEvent.click(screen.getByRole('checkbox', { name: /Saya sudah memeriksa bukti/ }))
    fireEvent.change(screen.getByRole('checkbox', { name: /Saya sudah memeriksa bukti/ }), { target: { checked: true } })
    await waitFor(() => {
      expect(screen.getByRole('radio', { name: 'Belum tercatat di server' })).toBeChecked()
      expect(screen.getByRole('checkbox', { name: /Saya sudah memeriksa bukti/ })).toBeChecked()
    })
    await waitFor(() =>
      expect(screen.getByRole('button', { name: /Selesai — kirim ulang tuple asli/ })).toBeEnabled(),
    )
    fireEvent.click(screen.getByRole('button', { name: /Selesai — kirim ulang tuple asli/ }))
    expect(mockedStatus).toHaveBeenCalledTimes(1)
    expect(mockedStatus).toHaveBeenCalledWith({ shift: 7, ref: payload.ref, operation_id: payload.operation_id })
    await waitFor(() => expect(mockedReceive).toHaveBeenCalledTimes(1))
    expect(mockedReceive.mock.calls[0][0]).toMatchObject(payload)
    await waitFor(() => expect(window.sessionStorage.getItem(getPendingStorageKey('kasir', 'delivery'))).toBeNull())
  })

  it('legacy pending recovers via legacy status', async () => {
    const payload = { shift: 7, qty: 10, ref: 'KRM-15122026-01', operation_id: 'op-legacy-1' }
    writePendingMutation('kasir', { kind: 'delivery', owner: 'kasir', payload })
    mockedLegacyStatus.mockResolvedValue({
      ok: true, shift: 7, ref: payload.ref, qty: 10, state: 'recorded',
    } as never)
    renderPage()
    await screen.findByText(/format lama/)
    fireEvent.click(screen.getByRole('button', { name: /Periksa status kiriman asli/ }))
    await screen.findByText(/Kiriman asli tercatat/)
    expect(await screen.findByRole('button', { name: /Selesai/ })).toBeInTheDocument()
  })
})
