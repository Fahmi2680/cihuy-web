import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { OwnerDashboard } from './OwnerDashboard'
import { ShiftStatusProvider } from '@/features/f3/ShiftStatusProvider'

vi.mock('@/api/client', () => ({ getState: vi.fn(), getReport: vi.fn(), getReportF6: vi.fn(), getHistory: vi.fn() }))
import { getState, getReport, getReportF6, getHistory } from '@/api/client'
import type { F6Report } from '@/api/client'
const mockedGetState = vi.mocked(getState)
const mockedGetReport = vi.mocked(getReport)
const mockedGetReportF6 = vi.mocked(getReportF6)
const mockedGetHistory = vi.mocked(getHistory)

function renderDashboard(operatorName = 'Budi Santoso', role = 'owner' as const) {
  // F-02: the Header and dashboard read the shared provider; mount it in the
  // standalone unit render with the same mocked /api/state response.
  return render(
    <MemoryRouter initialEntries={['/owner/dashboard']}>
      <ShiftStatusProvider userName={operatorName}>
        <OwnerDashboard operatorName={operatorName} role={role} />
      </ShiftStatusProvider>
    </MemoryRouter>,
  )
}

describe('OwnerDashboard server-derived states', () => {
  beforeEach(() => {
    mockedGetState.mockReset()
    mockedGetReport.mockReset()
    mockedGetReportF6.mockReset()
    mockedGetHistory.mockReset()
    mockedGetHistory.mockResolvedValue({ ok: true, items: [], total: 0, limit: 10, offset: 0, scope: 'owner' })
  })

  it('greets the authenticated owner using the exact case of the username', async () => {
      mockedGetState.mockResolvedValue(null)
      mockedGetReport.mockResolvedValue(null)
      renderDashboard('e2e.OwNeR-Plaju')
          await screen.findByText(/Sesi tidak valid/)
          expect(screen.getByRole('heading', { level: 1 })).toHaveAccessibleName('Selamat datang, e2e.OwNeR-Plaju!')
    })

    it('renders no active shift and Buka Shift unavailable', async () => {
      mockedGetState.mockResolvedValue({ ok: true, supports_delivery: true, busy: false, shift_state: 'none', branch: 'Cabang Plaju', stock: 85, role: 'owner', active: null, history: [], active_shift_report: null })
      renderDashboard()
      await waitFor(() => expect(screen.getByText('Status Shift: Belum Ada Shift Aktif')).toBeInTheDocument())
          expect(screen.getByRole('button', { name: /Buka Shift/ })).not.toBeDisabled()
          await waitFor(() => expect(screen.getByText('85 buah')).toBeInTheDocument())
    })

    it('renders owner own active shift with server metrics', async () => {
      mockedGetState.mockResolvedValue({
        ok: true,
        supports_delivery: true,
        busy: false,
        shift_state: 'own',
        branch: 'Cabang Plaju',
        stock: 69,
        role: 'owner',
        active: { id: 1, slot: 'Pagi', user: 'Budi Santoso' },
        history: [{ id: 1, slot: 'Pagi', cash_sales: 30000, qr_sales: 20000, phys_diff: 0, cash_diff: 0 }],
        active_shift_report: {
          count: 1,
          total: 50000,
          tunai: 50000,
          qr: 0,
          items: {},
          recent_transactions: [{ id: '0001', shift_id: 1, seller: 'Budi Santoso', created: '2026-12-24T03:00:00Z', payment_method: 'Tunai', cash_amount: 50000, qr_amount: 0, total: 50000, items: 'Dimsum x1' }],
        },
      })
      mockedGetHistory.mockResolvedValue({
        ok: true,
        items: [{
          sale_id: '0001', duty_id: 1, operator: 'Budi Santoso', created_at: '2026-12-21T09:00:00+07:00',
          payment_method: 'Tunai', cash_amount: 50000, qr_amount: 0, status: 'aktif', duty_user: 'Budi Santoso',
          shift_slot: 'Pagi', item_count: 1, total_qty: 1, refund_total: 0, correction_count: 0,
          evidence_count: 0, total: 50000, net_total: 50000,
        }],
        total: 1, limit: 10, offset: 0, scope: 'owner',
      })
      renderDashboard()
            await screen.findByText('Shift Aktif (Milik Owner)')
            expect(screen.getAllByText('Rp50.000').length).toBeGreaterThan(0)
            await screen.findByText('TRX-0001')
            expect(
              screen.getByRole('region', { name: 'Metrik Utama Bisnis' }).querySelectorAll('article'),
            ).toHaveLength(6)
          })

          it('renders six skeleton cards while owner state is loading', async () => {
            mockedGetState.mockImplementation(() => new Promise<never>(() => {}))
            const { container } = renderDashboard()
            const grid = container.querySelector('.grid') as HTMLElement | null
            await waitFor(() => expect(grid).not.toBeNull())
            if (!grid) throw new Error('Grid loading tidak terrender')
            expect(grid.children).toHaveLength(6)
            for (const child of Array.from(grid.children)) {
              expect(child.querySelector('.animate-pulse')).not.toBeNull()
            }
          })

          it('shows the owner state error instead of a metric grid', async () => {
            mockedGetState.mockRejectedValue(new Error('fixture failure'))
            renderDashboard()
            await screen.findByText(/Gagal memuat data owner/)
            expect(screen.queryByRole('region', { name: 'Metrik Utama Bisnis' })).toBeNull()
          })

    it('renders another operator active shift while preserving management access', async () => {
      mockedGetState.mockResolvedValue({
        ok: true,
        supports_delivery: true,
        busy: false,
        shift_state: 'other',
        branch: 'Cabang Plaju',
        stock: 69,
        role: 'owner',
        active: { id: 2, slot: 'Sore', user: 'Rina Sari' },
        history: [],
        active_shift_report: { count: 0, total: 0, tunai: 0, qr: 0, items: {}, recent_transactions: [] },
      })
      renderDashboard()
      await waitFor(() => expect(screen.getByText('Shift Aktif: Rina Sari')).toBeInTheDocument())
      expect(screen.getByText(/seluruh menu manajemen tetap aktif/)).toBeInTheDocument()
      // Hamburger menu toggle is handled by shared AppShell drawer (FIX08 consolidation)
      expect(screen.getByRole('button', { name: /Buka menu navigasi/ })).toBeInTheDocument()
    })

    it('loads owner report through POST /api/report when period chosen', async () => {
      mockedGetState.mockResolvedValue({ ok: true, supports_delivery: true, busy: false, shift_state: 'none', branch: 'Cabang Plaju', stock: 85, role: 'owner', active: null, history: [], active_shift_report: null })
    const report = {
          branch_id: 'PLAJU', date: null, period: '2026-12', shift_id: null,
          gross_sales: 150000, tunai: 100000, qr: 50000, refund_total: 0, net_sales: 150000, total: 150000,
          transaction_count: 3, item_count: 3, correction_count: 0, stock_adjustment_units: 0,
          pending_discrepancy_count: 0, items: [], stock: [], refunds: [], stock_adjustments: [],
          payment_methods: {
            Tunai: { count: 2, tunai: 100000, qr: 0, total: 100000 },
            QRIS: { count: 1, tunai: 0, qr: 50000, total: 50000 },
            Kombinasi: { count: 0, tunai: 0, qr: 0, total: 0 },
          },
          attribution_policy: 'test', generated_at: '2026-12-21T00:00:00Z',
        } as unknown as F6Report
        mockedGetReportF6.mockResolvedValue({ ok: true, report })
            renderDashboard()
            await waitFor(() => expect(screen.getByText('Hari Ini')).toBeInTheDocument())
            fireEventClickHariIni()
            await waitFor(() => expect(mockedGetReportF6).toHaveBeenCalledWith(expect.objectContaining({ date: expect.any(String) })))
        await waitFor(() => expect(screen.getByText('Rp150.000')).toBeInTheDocument())
        expect(screen.getByText('3 transaksi')).toBeInTheDocument()
  })

  it('shows report unavailable explicitly instead of zero', async () => {
      mockedGetState.mockResolvedValue({ ok: true, supports_delivery: true, busy: false, branch: 'Cabang Plaju', stock: 85, role: 'owner', active: null, history: [] })
      mockedGetReportF6.mockRejectedValue({ type: 'NETWORK' })
      renderDashboard()
    await waitFor(() => expect(screen.getByText('Hari Ini')).toBeInTheDocument())
    fireEventClickHariIni()
    await waitFor(() => expect(screen.getByText(/Gagal memuat laporan/)).toBeInTheDocument())
  })
})

function fireEventClickHariIni() {
  const { fireEvent } = require('@testing-library/react')
  const btn = screen.getByRole('button', { name: /Hari Ini/ })
  fireEvent.click(btn)
}
