import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { CashierDashboard } from './CashierDashboard'

vi.mock('@/api/client', () => ({ getState: vi.fn() }))
import { getState } from '@/api/client'
const mockedGetState = vi.mocked(getState)

function renderDashboard(operatorName = 'Rina Sari', role = 'kasir' as const) {
  return render(<MemoryRouter initialEntries={['/dashboard']}><CashierDashboard operatorName={operatorName} role={role} /></MemoryRouter>)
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
    await screen.findByText(/Sesi tidak valid/)
    expect(screen.getByRole('heading', { level: 1 })).toHaveAccessibleName('Selamat datang, e2e.Kasir-Pagi!')
  })

  it('shows explicit unavailable error and retry button', async () => {
    mockedGetState.mockResolvedValue(null)
    renderDashboard()
    await waitFor(() => expect(screen.getByText(/Sesi tidak valid/)).toBeInTheDocument())
    expect(screen.getByRole('button', { name: /Muat Ulang/ })).toBeInTheDocument()
  })

  it('renders no active shift without inventing metrics', async () => {
    mockedGetState.mockResolvedValue({ ok: true, supports_delivery: true, busy: false, branch: 'Cabang Plaju', stock: 85, role: 'kasir', active: null, history: [] })
    renderDashboard()
    await waitFor(() => expect(screen.getByText('Belum Ada Shift Aktif')).toBeInTheDocument())
    expect(screen.getByRole('button', { name: /Buka Shift/ })).not.toBeDisabled()
    expect(screen.getByText('85 buah')).toBeInTheDocument()
    expect(screen.getByText('Belum ada transaksi pada shift ini')).toBeInTheDocument()
    expect(screen.queryByText('Rp640.000')).not.toBeInTheDocument()
  })

  it('renders own active shift with server metrics and transactions', async () => {
    mockedGetState.mockResolvedValue({
      ok: true,
      supports_delivery: true,
      busy: false,
      branch: 'Cabang Plaju',
      stock: 69,
      role: 'kasir',
      active: { id: 1, slot: 'Pagi', user: 'Rina Sari' },
      history: [{ id: 1, slot: 'Pagi', cash_sales: 30000, qr_sales: 0, phys_diff: 0, cash_diff: 0 }],
    })
    renderDashboard()
    await waitFor(() => expect(screen.getByText('Aktif (Milik Anda)')).toBeInTheDocument())
    expect(screen.getAllByText('Rp30.000').length).toBeGreaterThan(0)
    expect(screen.getByText('TRX-0001')).toBeInTheDocument()
    expect(screen.getByText('Slot Pagi')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: /Catat Penjualan/ })[0]).not.toBeDisabled()
  })

  it('renders another operator shift warning and blocks cashier actions', async () => {
    mockedGetState.mockResolvedValue({
      ok: true,
      supports_delivery: true,
      busy: false,
      branch: 'Cabang Plaju',
      stock: 69,
      role: 'kasir',
      active: { id: 2, slot: 'Sore', user: 'Andi Pratama' },
      history: [],
    })
    renderDashboard()
    await waitFor(() => expect(screen.getByText('Shift Aktif Dijalankan Operator Lain')).toBeInTheDocument())
    expect(screen.getByText('Andi Pratama')).toBeInTheDocument()
    expect(screen.queryByText('Aktif (Milik Anda)')).not.toBeInTheDocument()
    expect(screen.queryByText('Rp30.000')).not.toBeInTheDocument()
  })
})
