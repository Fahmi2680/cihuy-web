import { useCallback, useEffect, useState } from 'react'
import { Link, useOutletContext } from 'react-router-dom'
import {
  getHistory,
  type HistorySale,
} from '@/api/client'
import { Button, Alert, LoadingSkeleton, EmptyState, StatusBadge } from '@/components/ui'
import { Header } from '@/components/layout/Header'

const LIMIT = 20

function formatWib(value?: string): string {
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

export function TransactionHistoryPage() {
  const context = useOutletContext<{ toggleDrawer: () => void }>()
  const toggleDrawer = context?.toggleDrawer ?? (() => {})
  const [items, setItems] = useState<HistorySale[]>([])
  const [total, setTotal] = useState(0)
  const [offset, setOffset] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [filters, setFilters] = useState({
    date: '',
    period: '',
    shift_id: '',
    operator: '',
    payment_method: '',
    status: '',
  })

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const body = {
        action: 'list' as const,
        limit: LIMIT,
        offset,
        ...(filters.date ? { date: filters.date } : {}),
        ...(filters.period ? { period: filters.period } : {}),
        ...(filters.shift_id ? { shift_id: Number(filters.shift_id) } : {}),
        ...(filters.operator ? { operator: filters.operator } : {}),
        ...(filters.payment_method ? { payment_method: filters.payment_method } : {}),
        ...(filters.status ? { status: filters.status } : {}),
      }
      const res = await getHistory(body)
      if (!res || res.ok !== true || !Array.isArray(res.items)) throw new Error('Respons riwayat tidak lengkap.')
      setItems(res.items)
      setTotal(res.total)
      setError(null)
    } catch {
      setError('Gagal memuat riwayat transaksi.')
    } finally {
      setLoading(false)
    }
  }, [offset, filters])

  useEffect(() => {
    void load()
  }, [load])

  const resetOffset = () => setOffset(0)

  const pages = Math.max(1, Math.ceil(total / LIMIT))
  const page = Math.floor(offset / LIMIT) + 1

  return (
    <div>
      <Header title="Riwayat Transaksi" onMenuToggle={toggleDrawer} />
      <main className="p-gutter-lg flex flex-col gap-gutter-md max-w-7xl">
        {error && <Alert title="Riwayat transaksi" variant="error" message={error} dismissible onDismiss={() => setError(null)} />}

        <section className="rounded border border-border-outline-variant bg-surface-low p-gutter-md flex flex-col gap-gutter-sm">
          <h2 className="font-title text-title-lg">Filter &amp; daftar transaksi</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-gutter-sm">
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
              Tanggal
              <input type="date" className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm" value={filters.date} onChange={(e) => { setFilters((f) => ({ ...f, date: e.target.value, period: '' })); resetOffset() }} />
            </label>
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
              Periode
              <input type="month" className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm" value={filters.period} onChange={(e) => { setFilters((f) => ({ ...f, period: e.target.value, date: '' })); resetOffset() }} />
            </label>
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
              Shift
              <input inputMode="numeric" placeholder="ID shift" className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm" value={filters.shift_id} onChange={(e) => { setFilters((f) => ({ ...f, shift_id: e.target.value })); resetOffset() }} />
            </label>
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
              Operator
              <input placeholder="Nama operator" className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm" value={filters.operator} onChange={(e) => { setFilters((f) => ({ ...f, operator: e.target.value })); resetOffset() }} />
            </label>
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
              Metode
              <select className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm" value={filters.payment_method} onChange={(e) => { setFilters((f) => ({ ...f, payment_method: e.target.value })); resetOffset() }}>
                <option value="">Semua</option>
                <option>Tunai</option>
                <option>QRIS</option>
                <option>Kombinasi</option>
              </select>
            </label>
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
              Status
              <select className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm" value={filters.status} onChange={(e) => { setFilters((f) => ({ ...f, status: e.target.value })); resetOffset() }}>
                <option value="">Semua</option>
                <option>aktif</option>
                <option>batal</option>
              </select>
            </label>
          </div>
          <div className="flex flex-wrap gap-gutter-sm">
            <Button variant="primary" size="sm" onClick={() => void load()} disabled={loading}>Terapkan filter</Button>
            <Button variant="outline" size="sm" onClick={() => { setFilters({ date: '', period: '', shift_id: '', operator: '', payment_method: '', status: '' }); resetOffset() }}>Reset</Button>
            <span className="font-body text-body-sm text-on-surface-variant ml-auto self-center">{total} transaksi</span>
          </div>
        </section>

        {loading ? (
          <LoadingSkeleton rows={6} />
        ) : items.length === 0 ? (
          <EmptyState icon="receipt_long" title="Belum ada transaksi" description="Sesuaikan filter atau perbarui daftar." />
        ) : (
          <div className="overflow-x-auto rounded border border-border-outline-variant">
            <table className="w-full text-body-sm">
              <thead className="bg-surface-container-low">
                <tr className="text-left font-label text-label-md text-on-surface-variant">
                  <th className="p-gutter-sm text-left">Transaksi</th>
                  <th className="p-gutter-sm text-left">Tanggal (WIB)</th>
                  <th className="p-gutter-sm text-left">Operator</th>
                  <th className="p-gutter-sm text-left">Metode</th>
                  <th className="p-gutter-sm text-right">Bruto</th>
                  <th className="p-gutter-sm text-right">Refund</th>
                  <th className="p-gutter-sm text-right">Net</th>
                  <th className="p-gutter-sm text-left">Status</th>
                  <th className="p-gutter-sm text-left">Aksi</th>
                </tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.sale_id} className="border-t border-border-outline-variant hover:bg-surface-container-low">
                    <td className="p-gutter-sm font-medium">#{item.sale_id}</td>
                    <td className="p-gutter-sm whitespace-nowrap">{formatWib(item.created_at)}</td>
                    <td className="p-gutter-sm">{item.operator}</td>
                    <td className="p-gutter-sm">{item.payment_method}</td>
                    <td className="p-gutter-sm text-right tabular-nums">{formatRupiah(item.total)}</td>
                    <td className="p-gutter-sm text-right tabular-nums">{formatRupiah(item.refund_total)}</td>
                    <td className="p-gutter-sm text-right tabular-nums">{formatRupiah(item.net_total)}</td>
                    <td className="p-gutter-sm"><StatusBadge variant={item.status === 'aktif' ? 'success' : 'warning'}>{item.status}</StatusBadge></td>
                    <td className="p-gutter-sm">
                      <Link to={`/transactions/${encodeURIComponent(item.sale_id)}`}>
                        <Button variant="secondary" size="sm">Detail</Button>
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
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