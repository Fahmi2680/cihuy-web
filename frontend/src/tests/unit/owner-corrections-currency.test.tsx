import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { OwnerCorrectionsPage } from '@/features/owner/OwnerCorrectionsPage'
import { listCorrections, createCorrection } from '@/features/f3/api'
import type { Correction } from '@/api/client'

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

const makeCorrection = (
  id: number,
  refundMethod: string,
  refundAmount: number,
): Correction => ({
  id,
  reference_type: 'sale',
  reference_id: `VIS-${String(id).padStart(3, '0')}`,
  reason: 'Uji format refund',
  actor: 'owner',
  time: '2026-12-19T10:00:00+07:00',
  operation_id: `op-${id}`,
  act_koreksi: 'retur',
  refund_method: refundMethod,
  refund_amount: refundAmount,
  payload_fingerprint: null,
  items: [
    {
      id,
      sale_id: `VIS-${String(id).padStart(3, '0')}`,
      catalog_id: 0,
      catalog_name: 'Dimsum Mentai',
      qty: 1,
      refund_method: refundMethod,
      refund_amount: refundAmount,
      stock_movement_id: null,
    },
  ],
})

beforeEach(() => {
  vi.mocked(listCorrections).mockReset()
  vi.mocked(createCorrection).mockReset()
})

describe('OwnerCorrectionsPage — format nominal Riwayat Koreksi', () => {
  it('menampilkan nominal Tunai, QRIS, nol, dan besar dalam format Rupiah id-ID', async () => {
    vi.mocked(listCorrections).mockResolvedValue({
      ok: true,
      corrections: [
        makeCorrection(1, 'Tunai', 28500),
        makeCorrection(2, 'QRIS', 1250000),
        makeCorrection(3, 'Tunai', 0),
        makeCorrection(4, 'QRIS', 1234567890),
      ],
    })

    render(
      <MemoryRouter>
        <OwnerCorrectionsPage />
      </MemoryRouter>,
    )

    expect(await screen.findByText('Tunai · Rp28.500')).toBeVisible()
    expect(screen.getByText('QRIS · Rp1.250.000')).toBeVisible()
    expect(screen.getByText('Tunai · Rp0')).toBeVisible()
    expect(screen.getByText('QRIS · Rp1.234.567.890')).toBeVisible()
    expect(screen.queryByText('Tunai · 28500')).not.toBeInTheDocument()
    expect(screen.queryByText('QRIS · 1250000')).not.toBeInTheDocument()
  })
})
