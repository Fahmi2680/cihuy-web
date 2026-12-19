import { useCallback, useEffect, useState } from 'react'
import { useOutletContext } from 'react-router-dom'
import { getReportF6, exportReportPdf, type F6Report } from '@/api/client'
import { Button, Alert, LoadingSkeleton, EmptyState, StatusBadge } from '@/components/ui'
import { Header } from '@/components/layout/Header'
import { ReportChartsSection } from '@/features/f6/ReportCharts'

function formatRupiah(value: number): string {
  return `${value < 0 ? '-' : ''}Rp${Math.abs(value).toLocaleString('id-ID')}`
}

export function OwnerReportsPage() {
  const context = useOutletContext<{ toggleDrawer: () => void }>()
  const toggleDrawer = context?.toggleDrawer ?? (() => {})
  const [report, setReport] = useState<F6Report | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [filters, setFilters] = useState({ date: '', period: '', shift_id: '' })
  const [exporting, setExporting] = useState(false)
  const [exportError, setExportError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const res = await getReportF6({
        ...(filters.date ? { date: filters.date } : {}),
        ...(filters.period ? { period: filters.period } : {}),
        ...(filters.shift_id ? { shift_id: Number(filters.shift_id) } : {}),
      })
      if (!res || res.ok !== true || !res.report) throw new Error('Respons laporan tidak lengkap.')
      setReport(res.report)
      setError(null)
    } catch {
      setError('Gagal memuat laporan keuangan.')
    } finally {
      setLoading(false)
    }
  }, [filters])

  useEffect(() => { void load() }, [load])

  const handleExport = async () => {
    setExporting(true)
    setExportError(null)
    try {
      await exportReportPdf({
        ...(filters.date ? { date: filters.date } : {}),
        ...(filters.period ? { period: filters.period } : {}),
        ...(filters.shift_id ? { shift_id: Number(filters.shift_id) } : {}),
      })
    } catch (e) {
      setExportError(e instanceof Error ? e.message : 'Ekspor PDF gagal.')
    } finally {
      setExporting(false)
    }
  }

  return (
    <div>
      <Header title="Laporan Keuangan" onMenuToggle={toggleDrawer} />
      <main className="p-gutter-lg flex flex-col gap-gutter-md max-w-7xl">
        {error && <Alert title="Laporan" variant="error" message={error} dismissible onDismiss={() => setError(null)} />}
        {exportError && <Alert title="Ekspor PDF" variant="error" message={exportError} dismissible onDismiss={() => setExportError(null)} />}

        <section className="rounded border border-border-outline-variant bg-surface-low p-gutter-md flex flex-col gap-gutter-sm">
          <h2 className="font-title text-title-lg">Filter periode</h2>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-gutter-sm">
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">Tanggal (WIB)<input type="date" className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm" value={filters.date} onChange={(e) => setFilters((f) => ({ ...f, date: e.target.value, period: '' }))} /></label>
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">Periode<input type="month" className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm" value={filters.period} onChange={(e) => setFilters((f) => ({ ...f, period: e.target.value, date: '' }))} /></label>
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">Shift<input inputMode="numeric" placeholder="ID shift" className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm" value={filters.shift_id} onChange={(e) => setFilters((f) => ({ ...f, shift_id: e.target.value }))} /></label>
          </div>
          <div className="flex flex-wrap gap-gutter-sm">
            <Button variant="primary" size="sm" onClick={() => void load()} disabled={loading}>Muat laporan</Button>
            <Button variant="secondary" size="sm" onClick={() => void handleExport()} disabled={exporting || loading} data-testid="report-export-pdf">
              {exporting ? 'Membuat PDF…' : 'Unduh PDF'}
            </Button>
          </div>
        </section>

        {loading ? <LoadingSkeleton rows={8} /> : report ? (
          <>
            <section className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-gutter-sm">
              {[
                ['Penjualan bruto', report.gross_sales],
                ['Tunai', report.tunai],
                ['QRIS', report.qr],
                ['Refund', report.refund_total],
                ['Penjualan bersih', report.net_sales],
                ['Jumlah transaksi', report.transaction_count],
              ].map(([label, value]) => (
                <div key={String(label)} className="rounded border border-border-outline-variant bg-surface-lowest p-gutter-md">
                  <div className="font-label text-label-md text-on-surface-variant">{label}</div>
                  <div className="font-title text-title-lg tabular-nums">{typeof value === 'number' && label !== 'Jumlah transaksi' ? formatRupiah(value) : value}</div>
                </div>
              ))}
            </section>

            <ReportChartsSection charts={report.charts} />

            <section className="rounded border border-border-outline-variant p-gutter-md flex flex-col gap-gutter-sm">
              <div className="flex flex-wrap items-center gap-gutter-sm">
                <h2 className="font-title text-title-lg">Rincian produk</h2>
                <span className="font-body text-body-sm text-on-surface-variant">{report.item_count} item</span>
              </div>
              {report.items.length === 0 ? <EmptyState icon="inventory_2" title="Belum ada item" description="Periode belum memiliki transaksi." /> : (
                <div className="overflow-x-auto">
                  <table className="w-full text-body-sm"><thead><tr className="text-left font-label text-label-md text-on-surface-variant"><th className="p-gutter-sm text-left">Produk</th><th className="p-gutter-sm text-right">Qty</th><th className="p-gutter-sm text-right">Subtotal</th></tr></thead><tbody>
                    {report.items.map((item) => <tr key={`${item.catalog_id}-${item.historical_name}`} className="border-t border-border-outline-variant"><td className="p-gutter-sm">{item.historical_name}</td><td className="p-gutter-sm text-right tabular-nums">{item.quantity}</td><td className="p-gutter-sm text-right tabular-nums">{formatRupiah(item.subtotal)}</td></tr>)}
                  </tbody></table>
                </div>
              )}
            </section>

            <section className="rounded border border-border-outline-variant p-gutter-md flex flex-col gap-gutter-sm">
              <h2 className="font-title text-title-lg">Ringkasan stok &amp; selisih</h2>
              <div className="font-body text-body-sm">Pending discrepancy: {report.pending_discrepancy_count} • Penyesuaian stok: {report.stock_adjustment_units} unit</div>
              <div className="overflow-x-auto">
                <table className="w-full text-body-sm"><thead><tr className="text-left font-label text-label-md text-on-surface-variant"><th className="p-gutter-sm text-left">Produk</th><th className="p-gutter-sm text-right">Book</th><th className="p-gutter-sm text-right">Pending</th><th className="p-gutter-sm text-right">Projected</th><th className="p-gutter-sm text-right">Safe</th><th className="p-gutter-sm text-left">Status</th></tr></thead><tbody>
                  {report.stock.map((item) => <tr key={item.catalog_id} className="border-t border-border-outline-variant"><td className="p-gutter-sm">{item.name}</td><td className="p-gutter-sm text-right tabular-nums">{item.book_stock}</td><td className="p-gutter-sm text-right tabular-nums">{item.pending_delta}</td><td className="p-gutter-sm text-right tabular-nums">{item.projected_physical}</td><td className="p-gutter-sm text-right tabular-nums">{item.safe_available}</td><td className="p-gutter-sm"><StatusBadge variant={item.pending_delta === 0 ? 'success' : 'warning'}>{item.case_status ?? 'normal'}</StatusBadge></td></tr>)}
                </tbody></table>
              </div>
            </section>

            <section className="rounded border border-border-outline-variant p-gutter-md flex flex-col gap-gutter-sm">
              <h2 className="font-title text-title-lg">Refund &amp; koreksi</h2>
              {report.refunds.length + report.stock_adjustments.length === 0 ? <EmptyState icon="tune" title="Belum ada refund/koreksi" description="Periode belum memiliki koreksi." /> : (
                <div className="overflow-x-auto">
                  <table className="w-full text-body-sm"><thead><tr className="text-left font-label text-label-md text-on-surface-variant"><th className="p-gutter-sm text-left">Koreksi</th><th className="p-gutter-sm text-left">Transaksi asal</th><th className="p-gutter-sm text-left">Jenis</th><th className="p-gutter-sm text-right">Qty</th><th className="p-gutter-sm text-right">Nominal</th><th className="p-gutter-sm text-left">Alasan</th></tr></thead><tbody>
                    {[...report.refunds, ...report.stock_adjustments].map((item, idx) => <tr key={`${item.correction_id}-${item.sale_id ?? item.catalog_id}-${idx}`} className="border-t border-border-outline-variant"><td className="p-gutter-sm">#{item.correction_id}</td><td className="p-gutter-sm">{item.sale_id ?? item.reference_id}</td><td className="p-gutter-sm">{item.refund_method}</td><td className="p-gutter-sm text-right tabular-nums">{item.qty}</td><td className="p-gutter-sm text-right tabular-nums">{formatRupiah(item.refund_amount)}</td><td className="p-gutter-sm">{item.reason}</td></tr>)}
                  </tbody></table>
                </div>
              )}
              <p className="font-body text-body-sm text-on-surface-variant">{report.attribution_policy}</p>
            </section>
          </>
        ) : <EmptyState icon="analytics" title="Laporan belum dimuat" description="Pilih periode lalu muat laporan." />}
      </main>
    </div>
  )
}