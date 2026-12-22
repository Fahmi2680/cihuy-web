import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom'
import { DeliveryHistoryPage } from '@/features/history/DeliveryHistoryPage'
import { listDeliveryHistory, getDeliveryDetail } from '@/features/f3/api'
import type { DeliveryHistoryItem } from '@/api/client'

vi.mock('@/features/f3/api', () => ({
  listDeliveryHistory: vi.fn(),
  getDeliveryDetail: vi.fn(),
}))

vi.mock('react-router-dom', async (importOriginal) => {
  const actual = await importOriginal<typeof import('react-router-dom')>()
  return {
    ...actual,
    useOutletContext: () => ({ toggleDrawer: vi.fn() }),
  }
})

const LocationProbe = () => {
  const location = useLocation()
  return <div data-testid="location-search">{location.search}</div>
}

const makeItem = (page: number, index: number): DeliveryHistoryItem => ({
  shift_id: page * 100 + index,
  ref: `KRM-P${page}-${index}`,
  receiver: 'kasir',
  received_at: '2026-12-19T10:00:00+07:00',
  source: 'Kiriman owner',
  note: null,
  operation_id: `op-${page}-${index}`,
  item_count: 1,
  total_quantity: 10,
})

function makeResponse(offset: number, total: number) {
  const page = Math.floor(offset / 20) + 1
  const count = Math.max(0, Math.min(20, total - offset))
  return {
    ok: true as const,
    items: Array.from({ length: count }, (_, index) => makeItem(page, index)),
    total,
    limit: 20,
    offset,
  }
}

let total = 200

beforeEach(() => {
  total = 200
  vi.mocked(listDeliveryHistory).mockReset()
  vi.mocked(getDeliveryDetail).mockReset()
  vi.mocked(listDeliveryHistory).mockImplementation(async (_limit, offset) => makeResponse(offset, total))
  vi.mocked(getDeliveryDetail).mockResolvedValue({
    header: {
      ...makeItem(10, 0),
      shift_id: 729,
      ref: 'KRM-P10-0',
      payload_fingerprint: null,
    },
    items: [{ catalog_id: 5, quantity: 10, historical_name: 'Stok Gabungan Dimsum', unit_snapshot: 'pcs', stock_movement_id: 1 }],
    legacy: false,
  })
})

afterEach(() => cleanup())

function renderHistory(initialUrl: string) {
  return render(
    <MemoryRouter initialEntries={[initialUrl]}>
      <Routes>
        <Route path="/inventory/history" element={<><DeliveryHistoryPage /><LocationProbe /></>} />
      </Routes>
    </MemoryRouter>,
  )
}

describe('DeliveryHistoryPage — URL page persistence', () => {
  it('memuat halaman 10 dari URL, mempertahankan URL, dan hanya memanggil API sekali', async () => {
    renderHistory('/inventory/history?page=10')
    expect(await screen.findByText('Halaman 10 dari 10')).toBeVisible()
    expect(screen.getByText('KRM-P10-0')).toBeVisible()
    expect(screen.getByTestId('location-search')).toHaveTextContent('?page=10')
    await waitFor(() => expect(listDeliveryHistory).toHaveBeenCalledTimes(1))
    expect(listDeliveryHistory).toHaveBeenCalledWith(20, 180)
  })

  it('membaca halaman 1 dari URL tanpa query lalu mengkanonikalisasi ke ?page=1', async () => {
    renderHistory('/inventory/history')
    expect(await screen.findByText('Halaman 1 dari 10')).toBeVisible()
    expect(screen.getByTestId('location-search')).toHaveTextContent('?page=1')
    await waitFor(() => expect(listDeliveryHistory).toHaveBeenCalledTimes(1))
    expect(listDeliveryHistory).toHaveBeenCalledWith(20, 0)
  })

  it('Perbarui mempertahankan halaman 10 dan tidak mengubah URL', async () => {
    renderHistory('/inventory/history?page=10')
    await screen.findByText('Halaman 10 dari 10')
    await waitFor(() => expect(listDeliveryHistory).toHaveBeenCalledTimes(1))
    fireEvent.click(screen.getByRole('button', { name: 'Perbarui' }))
    await waitFor(() => expect(listDeliveryHistory).toHaveBeenCalledTimes(2))
    expect(listDeliveryHistory).toHaveBeenLastCalledWith(20, 180)
    expect(screen.getByText('Halaman 10 dari 10')).toBeVisible()
    expect(screen.getByTestId('location-search')).toHaveTextContent('?page=10')
  })

  it('membuka dan menutup modal Detail tidak mengubah halaman 10 atau URL', async () => {
    renderHistory('/inventory/history?page=10')
    await screen.findByText('Halaman 10 dari 10')
    await waitFor(() => expect(listDeliveryHistory).toHaveBeenCalledTimes(1))
    fireEvent.click(screen.getAllByRole('button', { name: 'Detail' })[0])
    expect(await screen.findByRole('dialog', { name: 'Detail Kiriman' })).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: 'Tutup' }))
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Detail Kiriman' })).not.toBeInTheDocument())
    expect(screen.getByText('Halaman 10 dari 10')).toBeVisible()
    expect(screen.getByTestId('location-search')).toHaveTextContent('?page=10')
    expect(listDeliveryHistory).toHaveBeenCalledTimes(1)
  })

  it('Berikutnya/Sebelumnya memperbarui URL dan memuat offset yang sesuai', async () => {
    renderHistory('/inventory/history?page=2')
    expect(await screen.findByText('Halaman 2 dari 10')).toBeVisible()
    await waitFor(() => expect(listDeliveryHistory).toHaveBeenCalledTimes(1))
    fireEvent.click(screen.getByRole('button', { name: 'Berikutnya' }))
    expect(await screen.findByText('Halaman 3 dari 10')).toBeVisible()
    await waitFor(() => expect(listDeliveryHistory).toHaveBeenLastCalledWith(20, 40))
    expect(screen.getByTestId('location-search')).toHaveTextContent('?page=3')
    fireEvent.click(screen.getByRole('button', { name: 'Sebelumnya' }))
    expect(await screen.findByText('Halaman 2 dari 10')).toBeVisible()
    await waitFor(() => expect(listDeliveryHistory).toHaveBeenLastCalledWith(20, 20))
    expect(screen.getByTestId('location-search')).toHaveTextContent('?page=2')
  })

  it.each(['abc', '-1', '0', '1.5', ''])('parameter page tidak valid (%j) fallback ke halaman 1', async (raw) => {
    renderHistory(`/inventory/history?page=${raw}`)
    expect(await screen.findByText('Halaman 1 dari 10')).toBeVisible()
    await waitFor(() => expect(listDeliveryHistory).toHaveBeenCalledTimes(1))
    expect(listDeliveryHistory).toHaveBeenCalledWith(20, 0)
    expect(screen.getByTestId('location-search')).toHaveTextContent('?page=1')
  })

  it('halaman melebihi halaman terakhir fallback ke halaman terakhir yang valid', async () => {
    renderHistory('/inventory/history?page=999')
    expect(await screen.findByText('Halaman 10 dari 10')).toBeVisible()
    await waitFor(() => expect(screen.getByTestId('location-search')).toHaveTextContent('?page=10'))
    await waitFor(() => expect(listDeliveryHistory).toHaveBeenLastCalledWith(20, 180))
    expect(screen.getByText('KRM-P10-0')).toBeVisible()
  })

  it('total data menyusut saat Perbarui fallback ke halaman terakhir yang tersedia', async () => {
    renderHistory('/inventory/history?page=10')
    await screen.findByText('Halaman 10 dari 10')
    total = 45
    fireEvent.click(screen.getByRole('button', { name: 'Perbarui' }))
    expect(await screen.findByText('Halaman 3 dari 3')).toBeVisible()
    await waitFor(() => expect(screen.getByTestId('location-search')).toHaveTextContent('?page=3'))
    await waitFor(() => expect(listDeliveryHistory).toHaveBeenLastCalledWith(20, 40))
  })
})
