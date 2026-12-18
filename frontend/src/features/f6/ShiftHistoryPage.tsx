import { useCallback, useEffect, useState } from 'react'
import { useOutletContext } from 'react-router-dom'
import { getShiftHistory, type ShiftHistoryItem } from '@/api/client'
import { Button, Alert, LoadingSkeleton, EmptyState, StatusBadge } from '@/components/ui'
import { Header } from '@/components/layout/Header'

const LIMIT = 20

function formatWib(value?: string | null): string {
  if (!value) return '—'
  const date = new Date(value.includes('T') ? value : value.replace(' ', 'T') + 'Z')
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('id-ID', {
    timeZone: 'Asia/Jakarta',
    day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit',
  }).format(date)
}

function formatRupiah(value: number): string {
  return `${value < 0 ? '-' : ''}Rp${Math.abs(value).toLocaleString('id-ID')}`
}

export function ShiftHistoryPage() {
  const context = useOutletContext<{ toggleDrawer: () => void }>()
  const toggleDrawer = context?.toggleDrawer ?? (() => {})
  const [items, setItems] = useState<ShiftHistoryItem[]>([])
  const [total, setTotal] = useState(0)
  const [offset, setOffset] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [filters, setFilters] = useState({ date: '', period: '', status: '', slot: '', operator: '' })

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const res = await getShiftHistory({
        limit: LIMIT,
        offset,
        ...(filters.date ? { date: filters.date } : {}),
        ...(filters.period ? { period: filters.period } : {}),
        ...(filters.status ? { status: filters.status as 'open' | 'closed' } : {}),
        ...(filters.slot ? { slot: filters.slot } : {}),
        ...(filters.operator ? { operator: filters.operator } : {}),
      })
      if (!res || res.ok !== true || !Array.isArray(res.items)) throw new Error('Respons riwayat shift tidak lengkap.')
      setItems(res.items)
      setTotal(res.total)
      setError(null)
    } catch {
      setError('Gagal memuat riwayat shift.')
    } finally {
      setLoading(false)
    }
  }, [offset, filters])

  useEffect(() => { void load() }, [load])

  const pages = Math.max(1, Math.ceil(total / LIMIT))
  const page = Math.floor(offset / LIMIT) + 1

  return (
    <div>
      <Header title="Riwayat Shift" onMenuToggle={toggleDrawer} />
      <main className="p-gutter-lg flex flex-col gap-gutter-md max-w-7xl">
        {error && <Alert title="Riwayat shift" variant="error" message={error} dismissible onDismiss={() => setError(null)} />}

        <section className="rounded border border-border-outline-variant bg-surface-low p-gutter-md flex flex-col gap-gutter-sm">
          <h2 className="font-title text-title-lg">Filter shift</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-gutter-sm">
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">Tanggal<input type="date" className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm" value={filters.date} onChange={(e) => { setFilters((f) => ({ ...f, date: e.target.value, period: '' })); setOffset(0) }} /></label>
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">Periode<input type="month" className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm" value={filters.period} onChange={(e) => { setFilters((f) => ({ ...f, period: e.target.value, date: '' })); setOffset(0) }} /></label>
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">Status<select className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm" value={filters.status} onChange={(e) => { setFilters((f) => ({ ...f, status: e.target.value })); setOffset(0) }}><option value="">Semua</option><option value="open">Buka</option><option value="closed">Tutup</option></select></label>
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">Slot<input placeholder="Pagi/Sore" className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm" value={filters.slot} onChange={(e) => { setFilters((f) => ({ ...f, slot: e.target.value })); setOffset(0) }} /></label>
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">Operator<input placeholder="Nama operator" className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm" value={filters.operator} onChange={(e) => { setFilters((f) => ({ ...f, operator: e.target.value })); setOffset(0) }} /></label>
          </div>
          <div className="flex flex-wrap gap-gutter-sm">
            <Button variant="primary" size="sm" onClick={() => void load()} disabled={loading}>Terapkan filter</Button>
            <Button variant="outline" size="sm" onClick={() => { setFilters({ date: '', period: '', status: '', slot: '', operator: '' }); setOffset(0) }}>Reset</Button>
            <span className="font-body text-body-sm text-on-surface-variant ml-auto self-center">{total} shift</span>
          </div>
        </section>

        {loading ? <LoadingSkeleton rows={6} /> : items.length === 0 ? (
          <EmptyState icon="schedule" title="Belum ada riwayat shift" description="Sesuaikan filter atau perbarui daftar." />
        ) : (
          <div className="overflow-x-auto rounded border border-border-outline-variant">
            <table className="w-full text-body-sm">
              <thead className="bg-surface-container-low"><tr className="text-left font-label text-label-md text-on-surface-variant">
                <th className="p-gutter-sm text-left">Shift</th><th className="p-gutter-sm text-left">Operator</th><th className="p-gutter-sm text-left">Slot</th>
                <th className="p-gutter-sm text-left">Dibuka</th><th className="p-gutter-sm text-left">Ditutup</th><th className="p-gutter-sm text-right">Penjualan</th>
                <th className="p-gutter-sm text-right">Refund</th><th className="p-gutter-sm text-right">Net</th><th className="p-gutter-sm text-left">Status</th>
              </tr></thead>
              <tbody>{items.map((item) => (
                <tr key={item.id} className="border-t border-border-outline-variant">
                  <td className="p-gutter-sm font-medium">#{item.id}</td>
                  <td className="p-gutter-sm">{item.user}</td>
                  <td className="p-gutter-sm">{item.slot}</td>
                  <td className="p-gutter-sm whitespace-nowrap">{formatWib(item.opened_at)}</td>
                  <td className="p-gutter-sm whitespace-nowrap">{formatWib(item.closed_at)}</td>
                  <td className="p-gutter-sm text-right tabular-nums">{formatRupiah(item.gross_sales)}</td>
                  <td className="p-gutter-sm text-right tabular-nums">{formatRupiah(item.refund_total)}</td>
                  <td className="p-gutter-sm text-right tabular-nums">{formatRupiah(item.net_sales)}</td>
                  <td className="p-gutter-sm"><StatusBadge variant={item.is_open ? 'warning' : 'success'}>{item.is_open ? 'Buka' : 'Tutup'}</StatusBadge></td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}

        <div className="flex items-center gap-gutter-sm">
          <Button variant="outline" size="sm" disabled={offset <= 0 || loading} onClick={() => setOffset(Math.max(0, offset - LIMIT))}>Sebelumnya</Button>
          <span className="font-body text-body-sm">Halaman {page} dari {pages}</span>
          <Button variant="outline" size="sm" disabled={offset + LIMIT >= total || loading} onClick={() => setOffset(offset + LIMIT)}>Berikutnya</Button>
        </div>
      </main>
    </div>
  )
}