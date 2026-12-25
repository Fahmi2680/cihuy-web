import { beforeEach, describe, expect, it, vi } from 'vitest'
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
  ok: true,
  role: 'kasir',
  branch: 'PLAJU',
  stock: 1019,
  supports_delivery: false,
  active: null,
  busy: false,
  shift_state: 'none',
  business_date: '2026-12-24',
  history: [],
  discrepancy_count: null,
  active_shift_report: null,
  report: { count: 0, total: 0, tunai: 0, qr: 0, items: {}, recent_transactions: [] },
} as unknown as StateResponse

function renderHeader(partial: Partial<StateResponse>) {
  vi.mocked(getState).mockResolvedValue({ ...base, ...partial } as StateResponse)
  return render(
    <MemoryRouter initialEntries={['/dashboard']}>
      <ShiftStatusProvider userName="tester">
        <Header title="Dashboard" onMenuToggle={vi.fn()} />
      </ShiftStatusProvider>
    </MemoryRouter>,
  )
}

describe('Header — F2 shift badge mapping', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('own shift renders "Shift Aktif" and not an empty badge', async () => {
    renderHeader({ shift_state: 'own', active: { id: 1, slot: 'Pagi', user: 'tester' } as StateResponse['active'] })
    expect(await screen.findByText('Shift Aktif')).toBeInTheDocument()
  })

  it('other operator renders "Operator Lain"', async () => {
    renderHeader({ shift_state: 'other', active: { id: 2, slot: 'Sore', user: 'other' } as StateResponse['active'] })
    expect(await screen.findByText('Operator Lain')).toBeInTheDocument()
  })

  it('none renders "Belum Ada Shift Aktif"', async () => {
    renderHeader({ shift_state: 'none', active: null })
    expect(await screen.findByText('Belum Ada Shift Aktif')).toBeInTheDocument()
  })
})