import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { ReportChartsSection } from '@/features/f6/ReportCharts'
import type { ReportChartsData } from '@/api/client'

const charts: ReportChartsData = {
  timezone: 'Asia/Jakarta',
  granularity: 'hour',
  timeline: Array.from({ length: 24 }, (_, hour) => ({
    key: `2026-12-18T${String(hour).padStart(2, '0')}`,
    label: `${String(hour).padStart(2, '0')}:00`,
    gross: hour === 9 ? 30000 : 0,
    refund: 0,
    net: hour === 9 ? 30000 : 0,
    tunai: hour === 9 ? 18000 : 0,
    qr: hour === 9 ? 12000 : 0,
    transactions: hour === 9 ? 2 : 0,
  })),
  payment_composition: { tunai: 18000, qr: 12000, total: 30000 },
  gross_vs_net: { gross: 30000, net: 30000 },
  top_products: [
    { catalog_id: 100, name: 'Dimsum Mentai', quantity: 3, subtotal: 60000 },
    { catalog_id: 101, name: 'Es Teh Manis', quantity: 2, subtotal: 11000 },
  ],
  top_products_basis: 'gross_quantity_before_returns',
}

describe('ReportChartsSection', () => {
  it('renders all report charts with actual labels and legends', () => {
    render(<ReportChartsSection charts={charts} />)
    expect(screen.getByTestId('report-charts')).toBeInTheDocument()
    expect(screen.getByText('Tren penjualan')).toBeInTheDocument()
    expect(screen.getByText('Perbandingan penjualan')).toBeInTheDocument()
    expect(screen.getByText('Komposisi pembayaran')).toBeInTheDocument()
    expect(screen.getByText('Produk terlaris')).toBeInTheDocument()
    expect(screen.getByText('Jumlah transaksi')).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /Tren penjualan per jam/i })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /Perbandingan penjualan bruto dan net/i })).toBeInTheDocument()
    const paymentChart = screen.getByRole('img', { name: /Komposisi pembayaran tunai dan QRIS/i })
    expect(paymentChart).toHaveClass('aspect-square', 'shrink-0', 'w-[clamp(220px,55%,320px)]')
    expect(paymentChart.parentElement).toHaveClass('min-h-[220px]', 'flex-1')
    expect(screen.getByRole('img', { name: /Produk terlaris/i })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /Jumlah transaksi per bucket waktu/i })).toBeInTheDocument()
    expect(screen.getAllByText('Dimsum Mentai').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Es Teh Manis').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Bruto').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Net').length).toBeGreaterThan(0)
  })

  it('shows clear empty state for a period without transactions', () => {
    const empty: ReportChartsData = {
      ...charts,
      timeline: charts.timeline.map((point) => ({ ...point, gross: 0, refund: 0, net: 0, tunai: 0, qr: 0, transactions: 0 })),
      payment_composition: { tunai: 0, qr: 0, total: 0 },
      gross_vs_net: { gross: 0, net: 0 },
      top_products: [],
    }
    render(<ReportChartsSection charts={empty} />)
    expect(screen.getByTestId('report-charts-empty')).toBeInTheDocument()
    expect(screen.getByText(/Belum ada transaksi pada periode ini/)).toBeInTheDocument()
  })

  it('renders nothing when charts payload is absent', () => {
    const { container } = render(<ReportChartsSection charts={undefined} />)
    expect(container).toBeEmptyDOMElement()
  })
})
