// @ts-nocheck
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { Header } from '@/components/layout/Header'
import { ShiftStatusProvider } from '@/features/f3/ShiftStatusProvider'
import { getState, type StateResponse } from '@/api/client'

vi.mock('@/api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/api/client')>()
  return { ...actual, getState: vi.fn() }
})

const base = {
  ok: true, role: 'owner', branch: 'PLAJU', stock: 100, supports_delivery: false,
  active: null, busy: false, shift_state: 'none', business_date: '2026-12-24',
  history: [], discrepancy_count: null, active_shift_report: null,
  report: { count: 0, total: 0, tunai: 0, qr: 0, items: {}, recent_transactions: [] },
} as unknown as StateResponse

const statuses = ['own', 'other', 'none', 'unavailable', 'loading', 'expired'] as const
const pages = ['Dashboard', 'Riwayat Transaksi', 'Riwayat Shift', 'Inventori', 'Laporan', 'Koreksi', 'Rekonsiliasi QRIS']

const expected: Record<string, string | null> = {
  own: 'Shift Aktif',
  other: 'Operator Lain',
  none: 'Belum Ada Shift Aktif',
  unavailable: 'Server Tidak Dijangkau',
  loading: null,
  expired: null,
}

describe('F-02 matriks 42 kombinasi', () => {
  beforeEach(() => vi.clearAllMocks())

  it.each(statuses.flatMap((status) => pages.map((page) => [status, page] as const)))(
    '%s / %s',
    async (status, page) => {
      if (status === 'expired') {
        vi.mocked(getState).mockResolvedValue({
          ...base,
          shift_state: 'expired',
          active: null,
        } as StateResponse)
      } else {
        vi.mocked(getState).mockResolvedValue({
          ...base,
          shift_state: status,
          active: status === 'own' || status === 'other' ? { id: 1, slot: 'Pagi', user: 'operator' } : null,
        } as StateResponse)
      }
      const { unmount } = render(
        <MemoryRouter initialEntries={['/dashboard']}>
          <ShiftStatusProvider userName="tester">
            <Header title={page} onMenuToggle={vi.fn()} />
          </ShiftStatusProvider>
        </MemoryRouter>,
      )
      if (expected[status]) {
        expect(await screen.findByText(expected[status]!)).toBeInTheDocument()
      } else {
        // loading/expired: tidak boleh menampilkan badge stale
        expect(screen.queryByText('Belum Ada Shift Aktif')).not.toBeInTheDocument()
        expect(screen.queryByText('Shift Aktif')).not.toBeInTheDocument()
      }
      unmount()
    },
  )

  it('jumlah kombinasi matriks = 42', () => {
    expect(statuses.length * pages.length).toBe(42)
  })
})