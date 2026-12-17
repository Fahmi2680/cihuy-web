// F3-C: Inventori & mutasi stok + selisih (SCR-O-08) — Owner.
import { useCallback, useEffect, useState } from 'react'
import { useOutletContext } from 'react-router-dom'
import {
  listStockMovements,
  listStockDiscrepancies,
  listInventory,
  type StockMovementItem,
  type StockDiscrepancyItem,
  type InventoryRow,
} from '@/features/f3/api'
import { getState, type StateResponse } from '@/api/client'
import { Button, Alert, LoadingSkeleton, StatusBadge, EmptyState, SummaryCard } from '@/components/ui'
import { Header } from '@/components/layout/Header'
import { stockMovementLabel, stockMovementVariant } from '@/features/f3/stockMovement'

const STATUS_LABEL: Record<string, string> = {
  pending: 'Menunggu',
  approved: 'Disetujui',
  rejected: 'Ditolak',
}

const formatQty = (value: number | null): string => (value === null ? '—' : String(value))

export function InventoryPage() {
  const context = useOutletContext<{ toggleDrawer: () => void }>()
  const toggleDrawer = context?.toggleDrawer ?? (() => {})
  const [state, setState] = useState<StateResponse | null>(null)
  const [movements, setMovements] = useState<StockMovementItem[]>([])
  const [discrepancies, setDiscrepancies] = useState<StockDiscrepancyItem[]>([])
  const [inventory, setInventory] = useState<InventoryRow[]>([])
  const [filter, setFilter] = useState<string>('')
  const [pendingTotal, setPendingTotal] = useState<number | null>(null)
  const [discLimit, setDiscLimit] = useState<number | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [dash, mov, disc, inv] = await Promise.all([
        getState(),
        listStockMovements(50),
        listStockDiscrepancies(filter || undefined),
        listInventory(),
      ])
      setState(dash)
      setMovements(mov?.stock_movement ?? [])
      setDiscrepancies(disc?.discrepancies ?? [])
      setInventory(inv?.inventory ?? [])
      setPendingTotal(typeof disc?.pending_count === 'number' ? disc.pending_count : null)
      setDiscLimit(typeof disc?.limit === 'number' ? disc.limit : null)
      setError(null)
    } catch {
      setError('Gagal memuat inventori.')
    } finally {
      setLoading(false)
    }
  }, [filter])

  useEffect(() => { void load() }, [load])

  if (loading) return <LoadingSkeleton rows={8} />


  const formatWib = (value?: string) => {
    if (!value) return '—'
    const date = new Date(value.includes('T') ? value : value.replace(' ', 'T') + 'Z')
    if (Number.isNaN(date.getTime())) return value
    return new Intl.DateTimeFormat('id-ID', { timeZone: 'Asia/Jakarta', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }).format(date)
  }

  return (
    <div>
      <Header title="Inventori & Mutasi Stok" onMenuToggle={toggleDrawer} />
      <main className="p-gutter-lg flex flex-col gap-gutter-md max-w-4xl">

      {error && <Alert title="Gagal memuat" variant="error" message={error} dismissible onDismiss={() => setError(null)} />}

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-gutter-sm">
        <SummaryCard label="Stok sistem" value={state ? `${state.stock} pcs` : '—'} icon="inventory_2" variant="info" />
        <SummaryCard label="Mutasi terbaru" value={`${movements.length}`} icon="receipt_long" />
        <SummaryCard label="Selisih pending" value={pendingTotal === null ? 'Tidak tersedia' : `${pendingTotal}`} icon="warning" variant={pendingTotal !== null && pendingTotal > 0 ? 'warning' : 'default'} />
      </div>

      <section className="flex flex-col gap-gutter-sm">
        <div className="flex items-center gap-gutter-sm">
          <h2 className="font-title text-title-lg">Saldo & Ketersediaan Stok</h2>
          <span className="font-body text-body-sm text-on-surface-variant">Hanya baca — tidak ada mutasi stok</span>
        </div>
        {inventory.length === 0 ? (
          <EmptyState icon="inventory_2" title="Belum ada data inventori" description="Saldo dan ketersediaan stok akan muncul di sini." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-body-sm">
              <thead>
                <tr className="text-left font-label text-label-md text-on-surface-variant">
                  <th className="py-gutter-xs">Produk</th><th className="py-gutter-xs">Mode</th>
                  <th className="py-gutter-xs">Saldo sistem</th><th className="py-gutter-xs">Ketersediaan aman</th>
                  <th className="py-gutter-xs">Dapat dijual</th><th className="py-gutter-xs">Dapat diterima</th>
                  <th className="py-gutter-xs">Catatan selisih</th>
                </tr>
              </thead>
              <tbody>
                {inventory.map((row) => (
                  <tr key={row.catalog_id} className="border-t border-border-outline-variant">
                    <td className="py-gutter-sm">{row.name}<span className="text-on-surface-variant"> · #{row.catalog_id}</span></td>
                    <td className="py-gutter-sm">{row.stock_mode}</td>
                    <td className="py-gutter-sm tabular-nums">{formatQty(row.system_quantity)}</td>
                    <td className="py-gutter-sm tabular-nums">{formatQty(row.available_quantity)}</td>
                    <td className="py-gutter-sm">{row.can_sell ? 'Ya' : 'Tidak'}</td>
                    <td className="py-gutter-sm">{row.can_receive ? 'Ya' : 'Tidak'}</td>
                    <td className="py-gutter-sm">
                      {row.case_status ? `Pending (${row.case_status}${row.case_version ? ` v${row.case_version}` : ''})` : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="font-body text-body-sm text-on-surface-variant">
          Independent memakai saldo ledger; shared_pool memakai komposisi dan aturan availability; untracked tanpa saldo stok.
          Selisih pending memakai angka aman. Data ini tidak dapat mengubah stok.
        </p>
      </section>

      <section className="flex flex-col gap-gutter-sm">
        <div className="flex items-center gap-gutter-sm">
          <h2 className="font-title text-title-lg">Riwayat Mutasi Stok</h2>
          <Button variant="outline" size="sm" onClick={() => void load()} disabled={loading}>Perbarui</Button>
        </div>
        {movements.length === 0 ? (
          <EmptyState icon="inventory_2" title="Belum ada mutasi" description="Mutasi akan muncul di sini." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-body-sm">
              <thead>
                <tr className="text-left font-label text-label-md text-on-surface-variant">
                  <th className="py-gutter-xs">ID</th><th className="py-gutter-xs">Tipe</th><th className="py-gutter-xs">Qty</th>
                  <th className="py-gutter-xs">Produk</th><th className="py-gutter-xs">Aktor</th><th className="py-gutter-xs">Referensi</th><th className="py-gutter-xs">Alasan</th>
                </tr>
              </thead>
              <tbody>
                {movements.map((m) => (
                  <tr key={m.id} className="border-t border-border-outline-variant">
                    <td className="py-gutter-sm tabular-nums">{m.id}</td>
                    <td className="py-gutter-sm"><StatusBadge variant={stockMovementVariant(m.type)}>{stockMovementLabel(m.type)}</StatusBadge></td>
                    <td className="py-gutter-sm tabular-nums">{m.quantity}</td>
                    <td className="py-gutter-sm">#{m.catalog_id}</td>
                    <td className="py-gutter-sm">{m.actor}</td>
                    <td className="py-gutter-sm">{m.reference_id ?? '—'}</td>
                    <td className="py-gutter-sm">{m.reason ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="flex flex-col gap-gutter-sm">
        <div className="flex items-center gap-gutter-sm">
          <h2 className="font-title text-title-lg">Temuan Selisih Stok</h2>
          <select value={filter} onChange={(e) => setFilter(e.target.value)} className="input-field min-h-[40px] w-auto" aria-label="Filter status selisih">
            <option value="">Semua</option>
            <option value="pending">Menunggu</option>
            <option value="approved">Disetujui</option>
            <option value="rejected">Ditolak</option>
          </select>
        </div>
        {discrepancies.length === 0 ? (
          <EmptyState icon="check_circle" title="Belum ada temuan" description="Temuan selisih akan muncul setelah penutupan shift dengan selisih." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-body-sm">
              <thead>
                <tr className="text-left font-label text-label-md text-on-surface-variant">
                  <th className="py-gutter-xs">ID</th><th className="py-gutter-xs">Shift</th>
                  <th className="py-gutter-xs">Stok Sistem</th><th className="py-gutter-xs">Stok Fisik</th>
                  <th className="py-gutter-xs">Selisih</th><th className="py-gutter-xs">Pelapor</th><th className="py-gutter-xs">Alasan</th><th className="py-gutter-xs">Waktu (WIB)</th>
                  <th className="py-gutter-xs">Status</th>
                </tr>
              </thead>
              <tbody>
                {discrepancies.map((d) => (
                  <tr key={d.id} className="border-t border-border-outline-variant">
                    <td className="py-gutter-sm tabular-nums">{d.id}</td>
                    <td className="py-gutter-sm tabular-nums">{d.duty_id}</td>
                    <td className="py-gutter-sm tabular-nums">{d.sys_stock_at_audit}</td>
                    <td className="py-gutter-sm tabular-nums">{d.phys_stock_at_audit}</td>
                    <td className="py-gutter-sm tabular-nums">{d.diff}</td>
                    <td className="py-gutter-sm">{d.reporter}</td>
                    <td className="py-gutter-sm">{d.reason ?? '—'}</td>
                    <td className="py-gutter-sm tabular-nums">{formatWib(d.reported_at)}</td>
                    <td className="py-gutter-sm">
                      <StatusBadge variant={d.check_status === 'pending' ? 'warning' : d.check_status === 'approved' ? 'success' : 'error'}>
                        {STATUS_LABEL[d.check_status] ?? d.check_status}
                      </StatusBadge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <p className="font-body text-body-sm text-on-surface-variant">
          Menampilkan hingga {discLimit ?? 100} temuan terbaru. Selisih dicatat sebagai pending. Persetujuan dan penyesuaian stok tetap di fase F5.
        </p>
      </section>
    </main>
    </div>
  )
}