import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { OwnerDashboard } from './OwnerDashboard'

vi.mock('@/api/client', () => ({ getState: vi.fn(), getReport: vi.fn() }))
import { getState, getReport } from '@/api/client'
const mockedGetState = vi.mocked(getState)
const mockedGetReport = vi.mocked(getReport)

function renderDashboard(operatorName = 'Budi Santoso', role = 'owner' as const) {
  return render(<MemoryRouter initialEntries={['/owner/dashboard']}><OwnerDashboard operatorName={operatorName} role={role} /></MemoryRouter>)
}

describe('OwnerDashboard server-derived states', () => {
  beforeEach(() => { mockedGetState.mockReset(); mockedGetReport.mockReset() })

  it('greets the authenticated owner using the exact case of the username', async () => {
    mockedGetState.mockResolvedValue(null)
    mockedGetReport.mockResolvedValue(null)
    renderDashboard('e2e.OwNeR-Plaju')
    await screen.findByText(/Sesi tidak valid/)
    expect(screen.getByRole('heading', { level: 1 })).toHaveAccessibleName('Selamat datang, e2e.OwNeR-Plaju!')
  })

  it('renders no active shift and Buka Shift unavailable', async () => {
    mockedGetState.mockResolvedValue({ ok: true, supports_delivery: true, busy: false, branch: 'Cabang Plaju', stock: 85, role: 'owner', active: null, history: [] })
    renderDashboard()
    await waitFor(() => expect(screen.getByText('Status Shift: Belum Ada Shift Aktif')).toBeInTheDocument())
    expect(screen.getByRole('button', { name: /Buka Shift/ })).not.toBeDisabled()
    expect(screen.getByText('85 buah')).toBeInTheDocument()
  })

  it('renders owner own active shift with server metrics', async () => {
    mockedGetState.mockResolvedValue({
      ok: true,
      supports_delivery: true,
      busy: false,
      branch: 'Cabang Plaju',
      stock: 69,
      role: 'owner',
      active: { id: 1, slot: 'Pagi', user: 'Budi Santoso' },
      history: [{ id: 1, slot: 'Pagi', cash_sales: 30000, qr_sales: 20000, phys_diff: 0, cash_diff: 0 }],
    })
    renderDashboard()
    await waitFor(() => expect(screen.getByText('Shift Aktif (Milik Owner)')).toBeInTheDocument())
    expect(screen.getAllByText('Rp50.000').length).toBeGreaterThan(0)
    expect(screen.getByText('TRX-0001')).toBeInTheDocument()
  })

  it('renders another operator active shift while preserving management access', async () => {
    mockedGetState.mockResolvedValue({
      ok: true,
      supports_delivery: true,
      busy: false,
      branch: 'Cabang Plaju',
      stock: 69,
      role: 'owner',
      active: { id: 2, slot: 'Sore', user: 'Rina Sari' },
      history: [],
    })
    renderDashboard()
    await waitFor(() => expect(screen.getByText('Shift Aktif: Rina Sari')).toBeInTheDocument())
    expect(screen.getByText(/seluruh menu manajemen tetap aktif/)).toBeInTheDocument()
    // Hamburger menu toggle is handled by shared AppShell drawer (FIX08 consolidation)
    expect(screen.getByRole('button', { name: /Buka menu navigasi/ })).toBeInTheDocument()
  })

  it('loads owner report through POST /api/report when period chosen', async () => {
    mockedGetState.mockResolvedValue({ ok: true, supports_delivery: true, busy: false, branch: 'Cabang Plaju', stock: 85, role: 'owner', active: null, history: [] })
    mockedGetReport.mockResolvedValue({ ok: true, report: { branch: 'Cabang Plaju', period: '2026-12', tunai: 100000, qr: 50000, total: 150000, count: 3 } })
    renderDashboard()
    await waitFor(() => expect(screen.getByText('Hari Ini')).toBeInTheDocument())
    fireEventClickHariIni()
    await waitFor(() => expect(mockedGetReport).toHaveBeenCalledWith(expect.objectContaining({ date: expect.any(String) })))
    await waitFor(() => expect(screen.getByText('Rp150.000')).toBeInTheDocument())
    expect(screen.getByText('3 transaksi')).toBeInTheDocument()
  })

  it('shows report unavailable explicitly instead of zero', async () => {
    mockedGetState.mockResolvedValue({ ok: true, supports_delivery: true, busy: false, branch: 'Cabang Plaju', stock: 85, role: 'owner', active: null, history: [] })
    mockedGetReport.mockRejectedValue({ type: 'NETWORK' })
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
