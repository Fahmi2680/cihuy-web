import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Link,
  useLocation,
  useOutletContext,
  useSearchParams,
} from 'react-router-dom'
import { getHistory, type HistorySale } from '@/api/client'
import {
  Button,
  Alert,
  LoadingSkeleton,
  EmptyState,
  StatusBadge,
} from '@/components/ui'
import { Header } from '@/components/layout/Header'

const LIMIT = 20

type HistoryFilters = {
  date: string
  period: string
  shift_id: string
  operator: string
  payment_method: string
  status: string
}

const EMPTY_FILTERS: HistoryFilters = {
  date: '',
  period: '',
  shift_id: '',
  operator: '',
  payment_method: '',
  status: '',
}

const PAYMENT_METHODS = ['Tunai', 'QRIS', 'Kombinasi'] as const
const STATUSES = ['aktif', 'batal'] as const

function isISODate(value: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false
  const [year, month, day] = value.split('-').map(Number)
  const date = new Date(Date.UTC(year, month - 1, day))
  return (
    date.getUTCFullYear() === year &&
    date.getUTCMonth() === month - 1 &&
    date.getUTCDate() === day
  )
}

function isPeriod(value: string): boolean {
  return /^\d{4}-(0[1-9]|1[0-2])$/.test(value)
}

function isPaymentMethod(value: string): boolean {
  return (PAYMENT_METHODS as readonly string[]).includes(value)
}

function isStatus(value: string): boolean {
  return (STATUSES as readonly string[]).includes(value)
}

function parseFilters(params: URLSearchParams): HistoryFilters {
  const date = params.get('date') ?? ''
  const period = params.get('period') ?? ''
  const shift_id = params.get('shift_id') ?? ''
  const operator = params.get('operator') ?? ''
  const payment_method = params.get('payment_method') ?? ''
  const status = params.get('status') ?? ''
  return {
    date: isISODate(date) ? date : '',
    period: isPeriod(period) ? period : '',
    shift_id: /^\d+$/.test(shift_id) ? shift_id : '',
    operator,
    payment_method: isPaymentMethod(payment_method) ? payment_method : '',
    status: isStatus(status) ? status : '',
  }
}

function parsePage(params: URLSearchParams): number {
  const raw = Number(params.get('page'))
  return Number.isInteger(raw) && raw > 0 ? raw : 1
}

function toSearchParams(
  filters: HistoryFilters,
  page: number,
): URLSearchParams {
  const params = new URLSearchParams()
  if (filters.date) params.set('date', filters.date)
  if (filters.period) params.set('period', filters.period)
  if (filters.shift_id) params.set('shift_id', filters.shift_id)
  if (filters.operator) params.set('operator', filters.operator)
  if (filters.payment_method)
    params.set('payment_method', filters.payment_method)
  if (filters.status) params.set('status', filters.status)
  if (page > 1) params.set('page', String(page))
  return params
}

function canonicalSearchParams(
  params: URLSearchParams,
  filters: HistoryFilters,
  page: number,
): URLSearchParams {
  const next = new URLSearchParams(params)
  const setOrRemove = (key: string, value: string) => {
    if (value) next.set(key, value)
    else next.delete(key)
  }
  setOrRemove('date', filters.date)
  setOrRemove('period', filters.period)
  setOrRemove('shift_id', filters.shift_id)
  setOrRemove('operator', filters.operator)
  setOrRemove('payment_method', filters.payment_method)
  setOrRemove('status', filters.status)
  if (page > 1) next.set('page', String(page))
  else next.delete('page')
  return next
}

function formatWib(value?: string): string {
  if (!value) return '—'
  const date = new Date(
    value.includes('T') ? value : value.replace(' ', 'T') + 'Z',
  )
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('id-ID', {
    timeZone: 'Asia/Jakarta',
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  }).format(date)
}

function formatRupiah(value: number): string {
  return `${value < 0 ? '-' : ''}Rp${Math.abs(value).toLocaleString('id-ID')}`
}

export function TransactionHistoryPage() {
  const context = useOutletContext<{ toggleDrawer: () => void }>()
  const toggleDrawer = context?.toggleDrawer ?? (() => {})
  const location = useLocation()
  const [searchParams, setSearchParams] = useSearchParams()
  const search = searchParams.toString()
  const filters = useMemo(() => parseFilters(searchParams), [search])
  const page = useMemo(() => parsePage(searchParams), [search])
  const [draft, setDraft] = useState<HistoryFilters>(filters)
  const [items, setItems] = useState<HistorySale[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const requestId = useRef(0)

  useEffect(() => {
    setDraft(filters)
  }, [filters])

  useEffect(() => {
    const next = canonicalSearchParams(searchParams, filters, page)
    if (next.toString() === searchParams.toString()) return
    setSearchParams(next, { replace: true })
  }, [searchParams, filters, page, setSearchParams])

  const load = useCallback(async () => {
    const request = ++requestId.current
    setLoading(true)
    try {
      const shiftId =
        filters.shift_id && /^\d+$/.test(filters.shift_id)
          ? Number(filters.shift_id)
          : null
      const body = {
        action: 'list' as const,
        limit: LIMIT,
        offset: (page - 1) * LIMIT,
        ...(filters.date ? { date: filters.date } : {}),
        ...(filters.period ? { period: filters.period } : {}),
        ...(shiftId !== null ? { shift_id: shiftId } : {}),
        ...(filters.operator ? { operator: filters.operator } : {}),
        ...(filters.payment_method
          ? { payment_method: filters.payment_method }
          : {}),
        ...(filters.status ? { status: filters.status } : {}),
      }
      const res = await getHistory(body)
      if (request !== requestId.current) return
      if (!res || res.ok !== true || !Array.isArray(res.items))
        throw new Error('Respons riwayat tidak lengkap.')
      setItems(res.items)
      setTotal(res.total)
      setError(null)
    } catch {
      if (request !== requestId.current) return
      setError('Gagal memuat riwayat transaksi.')
    } finally {
      if (request === requestId.current) setLoading(false)
    }
  }, [filters, page])

  useEffect(() => {
    void load()
  }, [load])

  const pages = Math.max(1, Math.ceil(total / LIMIT))

  useEffect(() => {
    if (loading || page <= pages) return
    setSearchParams(toSearchParams(filters, pages), { replace: true })
  }, [loading, page, pages, filters, setSearchParams])

  const applyFilters = (next: HistoryFilters) => {
    setDraft(next)
    setSearchParams(toSearchParams(next, 1))
  }

  const goPage = (nextPage: number) => {
    if (nextPage === page) return
    setSearchParams(toSearchParams(filters, nextPage))
  }

  const resetFilters = () => {
    setDraft(EMPTY_FILTERS)
    setSearchParams(new URLSearchParams())
  }

  return (
    <div>
      <Header title="Riwayat Transaksi" onMenuToggle={toggleDrawer} />
      <main className="p-gutter-lg flex flex-col gap-gutter-md max-w-7xl">
        {error && (
          <Alert
            title="Riwayat transaksi"
            variant="error"
            message={error}
            dismissible
            onDismiss={() => setError(null)}
          />
        )}

        <section className="rounded border border-border-outline-variant bg-surface-low p-gutter-md flex flex-col gap-gutter-sm">
          <h2 className="font-title text-title-lg">
            Filter &amp; daftar transaksi
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-gutter-sm">
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
              Tanggal
              <input
                type="date"
                className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm"
                value={draft.date}
                onChange={(e) =>
                  setDraft((f) => ({ ...f, date: e.target.value, period: '' }))
                }
              />
            </label>
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
              Periode
              <input
                type="month"
                className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm"
                value={draft.period}
                onChange={(e) =>
                  setDraft((f) => ({ ...f, period: e.target.value, date: '' }))
                }
              />
            </label>
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
              Shift
              <input
                inputMode="numeric"
                placeholder="ID shift"
                className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm"
                value={draft.shift_id}
                onChange={(e) =>
                  setDraft((f) => ({ ...f, shift_id: e.target.value }))
                }
              />
            </label>
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
              Operator
              <input
                placeholder="Nama operator"
                className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm"
                value={draft.operator}
                onChange={(e) =>
                  setDraft((f) => ({ ...f, operator: e.target.value }))
                }
              />
            </label>
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
              Metode
              <select
                className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm"
                value={draft.payment_method}
                onChange={(e) =>
                  setDraft((f) => ({ ...f, payment_method: e.target.value }))
                }
              >
                <option value="">Semua</option>
                <option>Tunai</option>
                <option>QRIS</option>
                <option>Kombinasi</option>
              </select>
            </label>
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
              Status
              <select
                className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm"
                value={draft.status}
                onChange={(e) =>
                  setDraft((f) => ({ ...f, status: e.target.value }))
                }
              >
                <option value="">Semua</option>
                <option>aktif</option>
                <option>batal</option>
              </select>
            </label>
          </div>
          <div className="flex flex-wrap gap-gutter-sm">
            <Button
              variant="primary"
              size="sm"
              onClick={() => applyFilters(draft)}
              disabled={loading}
            >
              Terapkan filter
            </Button>
            <Button variant="outline" size="sm" onClick={resetFilters}>
              Reset
            </Button>
            <span className="font-body text-body-sm text-on-surface-variant ml-auto self-center">
              {total} transaksi
            </span>
          </div>
        </section>

        {loading ? (
          <LoadingSkeleton rows={6} />
        ) : items.length === 0 ? (
          <EmptyState
            icon="receipt_long"
            title="Belum ada transaksi"
            description="Sesuaikan filter atau perbarui daftar."
          />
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
                  <tr
                    key={item.sale_id}
                    className="border-t border-border-outline-variant hover:bg-surface-container-low"
                  >
                    <td className="p-gutter-sm font-medium">#{item.sale_id}</td>
                    <td className="p-gutter-sm whitespace-nowrap">
                      {formatWib(item.created_at)}
                    </td>
                    <td className="p-gutter-sm">{item.operator}</td>
                    <td className="p-gutter-sm">{item.payment_method}</td>
                    <td className="p-gutter-sm text-right tabular-nums">
                      {formatRupiah(item.total)}
                    </td>
                    <td className="p-gutter-sm text-right tabular-nums">
                      {formatRupiah(item.refund_total)}
                    </td>
                    <td className="p-gutter-sm text-right tabular-nums">
                      {formatRupiah(item.net_total)}
                    </td>
                    <td className="p-gutter-sm">
                      <StatusBadge
                        variant={
                          item.status === 'aktif' ? 'success' : 'warning'
                        }
                      >
                        {item.status}
                      </StatusBadge>
                    </td>
                    <td className="p-gutter-sm">
                      <Link
                                              to={`/transactions/${encodeURIComponent(item.sale_id)}?returnTo=${encodeURIComponent(`/history${location.search}`)}`}
                                              className="inline-flex items-center min-h-[24px]"
                                            >
                        <Button variant="secondary" size="sm">
                          Detail
                        </Button>
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="flex items-center gap-gutter-sm">
          <Button
            variant="outline"
            size="sm"
            disabled={page <= 1 || loading}
            onClick={() => goPage(page - 1)}
          >
            Sebelumnya
          </Button>
          <span className="font-body text-body-sm">
            Halaman {page} dari {pages}
          </span>
          <Button
            variant="outline"
            size="sm"
            disabled={page >= pages || loading}
            onClick={() => goPage(page + 1)}
          >
            Berikutnya
          </Button>
        </div>
      </main>
    </div>
  )
}
