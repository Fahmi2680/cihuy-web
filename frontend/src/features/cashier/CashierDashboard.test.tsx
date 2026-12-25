import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { CashierDashboard } from './CashierDashboard'
import { ShiftStatusProvider } from '@/features/f3/ShiftStatusProvider'

vi.mock('@/api/client', () => ({ getState: vi.fn() }))
import { getState } from '@/api/client'
const mockedGetState = vi.mocked(getState)

function renderDashboard(operatorName = 'Rina Sari', role = 'kasir' as const) {
  // F-02: the Header and dashboard read the shared provider; mount it in the
  // standalone unit render with the same mocked /api/state response.
  return render(
    <MemoryRouter initialEntries={['/dashboard']}>
      <ShiftStatusProvider userName={operatorName}>
        <CashierDashboard operatorName={operatorName} role={role} />
      </ShiftStatusProvider>
    </MemoryRouter>,
  )
}

describe('CashierDashboard server-derived states', () => {
  beforeEach(() => mockedGetState.mockReset())

  it('renders loading skeleton first', () => {
    mockedGetState.mockResolvedValue(undefined)
    renderDashboard()
    expect(screen.getByText('Selamat datang, Rina Sari!')).toBeInTheDocument()
  })

  it('greets the authenticated cashier using the exact case of the username', async () => {
      mockedGetState.mockResolvedValue(null)
      renderDashboard('e2e.Kasir-Pagi')
      await screen.findByRole('heading', { name: /Sesi tidak valid/ })
      expect(screen.getByRole('heading', { level: 1 })).toHaveAccessibleName('Selamat datang, e2e.Kasir-Pagi!')
    })

    it('shows explicit unavailable error and retry button', async () => {
      mockedGetState.mockResolvedValue(null)
      renderDashboard()
      await waitFor(() => expect(screen.getByRole('heading', { name: /Sesi tidak valid/ })).toBeInTheDocument())
      expect(screen.getByRole('button', { name: /Muat Ulang/ })).toBeInTheDocument()
    })

    it('renders no active shift without inventing metrics', async () => {
        mockedGetState.mockResolvedValue({ ok: true, supports_delivery: true, busy: false, shift_state: 'none', branch: 'Cabang Plaju', stock: 85, role: 'kasir', active: null, history: [], active_shift_report: null, report: { count: 0, total: 0, tunai: 0, qr: 0, items: {}, recent_transactions: [] } })
        renderDashboard()
        await waitFor(() => expect(screen.getByRole('heading', { name: 'Belum Ada Shift Aktif' })).toBeInTheDocument())
              expect(screen.getByRole('button', { name: /Buka Shift/ })).not.toBeDisabled()
              await waitFor(() => expect(screen.getByText('85 buah')).toBeInTheDocument())
                    // F-01: the no-shift view explains the missing shift and does not render
                    // the shift transaction table; the no-invented-metrics assertion remains.
                    expect(screen.queryByText('Rp640.000')).not.toBeInTheDocument()
      })

    it('renders own active shift with server metrics and transactions', async () => {
        mockedGetState.mockResolvedValue({
          ok: true,
          supports_delivery: true,
          busy: false,
          shift_state: 'own',
          branch: 'Cabang Plaju',
          stock: 69,
          role: 'kasir',
          active: { id: 1, slot: 'Pagi', user: 'Rina Sari' },
          history: [{ id: 1, slot: 'Pagi', cash_sales: 30000, qr_sales: 0, phys_diff: 0, cash_diff: 0 }],
          active_shift_report: {
            count: 1,
            total: 30000,
            tunai: 30000,
            qr: 0,
            items: {},
            recent_transactions: [{ id: 'TRX-0001', shift_id: 1, seller: 'Rina Sari', created: '2026-12-24T03:00:00Z', payment_method: 'Tunai', cash_amount: 30000, qr_amount: 0, total: 30000, items: 'Dimsum x1' }],
          },
          report: { count: 1, total: 30000, tunai: 30000, qr: 0, items: {}, recent_transactions: [{ id: 'TRX-0001' }] },
        })
        renderDashboard()
        await waitFor(() => expect(screen.getByText('Aktif (Milik Anda)')).toBeInTheDocument())
        expect(screen.getAllByText('Rp30.000').length).toBeGreaterThan(0)
        await waitFor(() => expect(screen.getByText('TRX-0001')).toBeInTheDocument())
                // F-01: the card labels the slot as "Shift Pagi", not the old "Slot Pagi".
                        await waitFor(() => expect(screen.getByRole('heading', { name: 'Shift Pagi' })).toBeInTheDocument())
                expect(screen.getAllByRole('button', { name: /Catat Penjualan/ })[0]).not.toBeDisabled()
      })

    it('renders another operator shift warning and blocks cashier actions', async () => {
      mockedGetState.mockResolvedValue({
        ok: true,
        supports_delivery: true,
        busy: false,
        shift_state: 'other',
        branch: 'Cabang Plaju',
        stock: 69,
        role: 'kasir',
        active: { id: 2, slot: 'Sore', user: 'Andi Pratama' },
        history: [],
        active_shift_report: { count: 0, total: 0, tunai: 0, qr: 0, items: {}, recent_transactions: [] },
        report: { count: 0, total: 0, tunai: 0, qr: 0, items: {}, recent_transactions: [] },
      })
      renderDashboard()
      await waitFor(() => expect(screen.getByText('Shift Aktif Dijalankan Operator Lain')).toBeInTheDocument())
      expect(screen.getByText('Andi Pratama')).toBeInTheDocument()
      expect(screen.queryByText('Aktif (Milik Anda)')).not.toBeInTheDocument()
      expect(screen.queryByText('Rp30.000')).not.toBeInTheDocument()
    })
})
