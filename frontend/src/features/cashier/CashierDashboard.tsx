/**
 * CashierDashboard — SCR-K-02 (shift aktif) + SCR-K-03 (shift tidak aktif).
 * All metrics/shift identity come from POST /api/state. No hardcoded values.
 * Props: operatorName, role. Shared Header + ResponsiveDrawer + shared logout.
 */

import { useEffect, useState } from 'react'
import { useNavigate, useOutletContext } from 'react-router-dom'
import Button from '@/components/ui/Button'
import { StatusBadge } from '@/components/ui/StatusBadge'
import { SummaryCard } from '@/components/ui/SummaryCard'
import { LoadingSkeleton } from '@/components/ui/LoadingSkeleton'
import { Header } from '@/components/layout/Header'
import { formatCurrency } from '@/types/index'
import { useShiftStatus } from '@/features/f3/ShiftStatusProvider'
import type { ActiveShiftReport } from '@/api/client'

interface Tx {
  id: string
  time: string
  item: string
  method: 'Tunai' | 'QRIS' | 'Kombinasi'
  total: number
}

interface CashierDashboardProps {
  operatorName: string
  greetingName?: string
  role: 'owner' | 'kasir'
}

function formatWib(value: string): string {
  if (!value) return '—'
  const date = new Date(value.includes('T') ? value : value.replace(' ', 'T') + 'Z')
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('id-ID', {
    timeZone: 'Asia/Jakarta',
    day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit',
  }).format(date)
}

function mapTx(tx: ActiveShiftReport['recent_transactions'][number]): Tx {
  return {
    id: tx.id,
    time: formatWib(tx.created),
    item: tx.items || '-',
    method: tx.payment_method,
    total: tx.total,
  }
}

export function CashierDashboard({ operatorName, greetingName, role }: CashierDashboardProps) {
  const context = useOutletContext<{ toggleDrawer: () => void }>()
  const toggleDrawer = context?.toggleDrawer ?? (() => {})
  const navigate = useNavigate()
  const { status, state, error, refresh } = useShiftStatus()
  const greeting = `Selamat datang, ${greetingName?.trim() ? greetingName : operatorName}!`
  const [branch, setBranch] = useState('Cabang Plaju')
  const [systemStock, setSystemStock] = useState<number | null>(null)
  const [active, setActive] = useState<{ id: number; slot: string; user: string } | null>(null)
  const [recentTransactions, setRecentTransactions] = useState<Tx[]>([])

  useEffect(() => {
    if (!state) return
    setBranch(state.branch || 'Cabang Plaju')
    setSystemStock(state.stock ?? null)
    setActive(state.active ?? null)
    const report = state.active_shift_report
    if (status === 'own' && report) {
      setRecentTransactions(report.recent_transactions.map(mapTx))
    } else {
      setRecentTransactions([])
    }
  }, [state, status])

  const isOther = status === 'other'
  const isOwn = status === 'own'
  const hasShift = isOwn || isOther
  const activeReport = state?.active_shift_report ?? null
  const totalSales = activeReport?.total ?? null

  if (status === 'loading') {
    return (
      <div className="w-full max-w-full min-w-0 basis-0 flex-none bg-surface text-on-surface" data-role={role}>
        <Header title={greeting} onMenuToggle={toggleDrawer} />
        <main className="flex-1 p-gutter-md sm:p-gutter-lg lg:p-gutter-xl flex flex-col gap-gutter-lg max-w-6xl w-full mx-auto">
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-gutter-md">
            {[1,2,3,4].map(i => <LoadingSkeleton key={i} rows={3} />)}
          </div>
          <LoadingSkeleton rows={5} className="mt-gutter-lg" />
        </main>
      </div>
    )
  }

  if (status === 'unavailable' || status === 'expired') {
      return (
        <div className="w-full max-w-full min-w-0 basis-0 flex-none bg-surface text-on-surface" data-role={role}>
          <Header title={greeting} onMenuToggle={toggleDrawer} />
          <main className="flex-1 p-gutter-md sm:p-gutter-lg lg:p-gutter-xl flex flex-col gap-gutter-lg max-w-6xl w-full mx-auto">
            <div className="p-gutter-xl flex-col items-center justify-center text-center gap-gutter-md">
              <div className="w-12 h-12 rounded-full bg-error-container text-on-error-container flex items-center justify-center">
                <span className="material-symbols-outlined text-[24px]" aria-hidden="true">error</span>
              </div>
              <h4 className="font-title text-title-md text-on-surface">{status === 'expired' ? 'Sesi tidak valid' : 'Gagal memuat data shift'}</h4>
              <p className="font-body text-body-sm text-on-surface-variant max-w-sm">{error ?? 'Coba lagi.'}</p>
              <Button type="button" variant="primary" onClick={() => refresh()}>Muat Ulang</Button>
            </div>
          </main>
        </div>
      )
    }

  return (
    <div className="w-full max-w-full min-w-0 basis-0 flex-none bg-surface text-on-surface" data-role={role}>
      <Header title={greeting} onMenuToggle={toggleDrawer} />
      <main className="flex-1 p-gutter-md sm:p-gutter-lg lg:p-gutter-xl flex flex-col gap-gutter-lg max-w-6xl w-full mx-auto">

        {isOwn && (
          <section id="k2-own-shift-banner" className="bg-surface-lowest border border-border-outline-variant rounded-md p-gutter-lg shadow-sm flex flex-col lg:flex-row lg:items-center justify-between gap-gutter-lg">
            <div className="flex flex-col gap-gutter-xs">
              <div className="flex flex-wrap items-center gap-gutter-sm">
                <h2 className="font-headline text-headline-md text-on-surface">Shift {active?.slot ?? 'Belum ditetapkan'}</h2>
                <StatusBadge variant="success">Aktif (Milik Anda)</StatusBadge>
              </div>
              <p className="font-body text-body-md text-on-surface-variant tabular-nums text-balance min-w-0">
                              Kasir: <span className="block min-w-0 max-w-full truncate font-medium text-on-surface" title={operatorName}>{operatorName}</span> • Cabang {branch}
                            </p>
            </div>
            <div className="flex flex-wrap items-center gap-gutter-sm">
              <Button type="button" variant="primary" onClick={() => navigate('/pos')}>
                              <span className="material-symbols-outlined text-[22px]" aria-hidden="true">point_of_sale</span>
                              <span>Catat Penjualan</span>
                            </Button>
              <Button type="button" variant="secondary" onClick={() => navigate('/inventory/delivery')}>
                <span className="material-symbols-outlined text-[20px] text-on-surface-variant" aria-hidden="true">inventory_2</span>
                <span>Terima Kiriman Stok</span>
              </Button>
              <Button type="button" variant="outline" onClick={() => navigate('/inventory/close')}>
                <span className="material-symbols-outlined text-[20px] text-on-surface-variant" aria-hidden="true">lock_clock</span>
                <span>Tutup Shift</span>
              </Button>
            </div>
          </section>
        )}

        {isOther && (
          <section className="bg-surface-lowest border border-border-outline-variant rounded-md p-gutter-lg shadow-sm flex flex-col gap-gutter-md">
            <div className="flex items-start gap-gutter-md">
              <div className="w-11 h-11 rounded-md bg-info-container text-on-info-container flex items-center justify-center shrink-0">
                <span className="material-symbols-outlined text-[22px]" aria-hidden="true">lock_person</span>
              </div>
              <div className="flex flex-col gap-gutter-xs">
                <div className="flex flex-wrap items-center gap-gutter-sm">
                  <h2 className="font-title text-title-lg text-on-surface">Shift Aktif Dijalankan Operator Lain</h2>
                  <StatusBadge variant="info">Operator Lain</StatusBadge>
                </div>
                <p className="font-body text-body-md text-on-surface-variant">
                  Shift sedang dijalankan oleh <span className="font-medium text-on-surface">{active?.user ?? 'Operator lain'}</span>. Anda tidak dapat mencatat penjualan, menerima stok, atau menutup shift milik kasir lain.
                </p>
              </div>
            </div>
          </section>
        )}

        {!hasShift && (
          <section className="bg-surface-lowest border border-border-outline-variant rounded-md p-gutter-lg shadow-sm flex flex-col gap-gutter-md">
            <div className="flex items-start gap-gutter-md">
              <div className="w-11 h-11 rounded-md bg-warning-container text-on-warning-container flex items-center justify-center shrink-0">
                <span className="material-symbols-outlined text-[22px]" aria-hidden="true">schedule</span>
              </div>
              <div className="flex flex-col gap-gutter-xs">
                <div className="flex flex-wrap items-center gap-gutter-sm">
                  <h2 className="font-title text-title-lg text-on-surface">Belum Ada Shift Aktif</h2>
                  <StatusBadge variant="warning">Belum dibuka</StatusBadge>
                </div>
                <p className="font-body text-body-md text-on-surface-variant">
                  Shift harus dibuka terlebih dahulu sebelum Anda dapat mencatat transaksi penjualan atau menerima kiriman stok di Cabang {branch}.
                </p>
              </div>
            </div>
            <SummaryCard label="Stok Sistem Tersedia" value={systemStock === null ? 'Tidak tersedia' : `${systemStock} buah`} icon="inventory_2" subtext="Cabang Plaju • Siap jual" />
            <Button type="button" variant="primary" onClick={() => navigate('/inventory/open')}>
              <span className="material-symbols-outlined text-[20px] text-on-surface-variant" aria-hidden="true">play_arrow</span>
              <span>Buka Shift</span>
            </Button>
          </section>
        )}

        {isOwn && activeReport && (
                  <section aria-label="Ringkasan Shift Aktif" className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-gutter-md">
                                      <SummaryCard label="Penjualan Shift Aktif" value={formatCurrency(activeReport.total)} icon="payments" subtext={`Shift ${active?.slot ?? ''} • ${active?.user ?? operatorName}`} />
                                      <SummaryCard label="Pendapatan Tunai Shift Aktif" value={formatCurrency(activeReport.tunai)} icon="universal_currency_alt" subtext="Tunai dari transaksi shift aktif" />
                                      <SummaryCard label="Pendapatan QRIS Shift Aktif" value={formatCurrency(activeReport.qr)} icon="qr_code_2" subtext="QRIS dari transaksi shift aktif" />
                                      <SummaryCard label="Jumlah Transaksi Shift Aktif" value={`${activeReport.count} transaksi`} icon="receipt_long" subtext="Transaksi pada shift aktif" />
                                    </section>
                )}

        {isOwn && (
                  <section aria-label="Transaksi Shift Aktif" className="bg-surface-lowest border border-border-outline-variant rounded-md shadow-sm flex flex-col min-w-0 overflow-x-auto">
                    <header className="p-gutter-lg border-b border-border-outline-variant flex flex-wrap items-center justify-between gap-gutter-sm">
                      <div className="flex flex-col gap-gutter-xs">
                        <h3 className="font-title text-title-lg text-on-surface">Transaksi Terbaru</h3>
                        <p className="font-body text-body-sm text-on-surface-variant">Transaksi pada shift aktif</p>
                      </div>
                    </header>
          {recentTransactions.length > 0 ? (
                      <div className="w-full min-w-0 overflow-x-auto">
                        <table className="w-full text-left border-collapse">
                                        <thead className="bg-surface-container-low border-b border-border-outline-variant">
                                          <tr>
                                            <th scope="col" className="px-gutter-lg py-gutter-sm text-on-surface-variant"><span className="font-label text-label-md">ID Transaksi</span></th>
                                            <th scope="col" className="px-gutter-lg py-gutter-sm text-on-surface-variant"><span className="font-label text-label-md">Waktu</span></th>
                                            <th scope="col" className="px-gutter-lg py-gutter-sm text-on-surface-variant"><span className="font-label text-label-md">Item</span></th>
                                            <th scope="col" className="px-gutter-lg py-gutter-sm text-on-surface-variant"><span className="font-label text-label-md">Metode</span></th>
                                            <th scope="col" className="px-gutter-lg py-gutter-sm text-on-surface-variant text-right"><span className="font-label text-label-md">Total</span></th>
                                          </tr>
                                        </thead>
                                        <tbody className="divide-y divide-border-outline-variant">
                                          {recentTransactions.map(tx => (
                                            <tr key={tx.id} className="hover:bg-surface-container-low transition-colors duration-state-change">
                                              <td className="px-gutter-lg py-gutter-md"><span className="font-mono text-mono-md text-on-surface">{tx.id}</span></td>
                                <td className="px-gutter-lg py-gutter-md"><span className="font-body text-body-md text-on-surface-variant tabular-nums">{tx.time}</span></td>
                                <td className="px-gutter-lg py-gutter-md"><span className="font-body text-body-md text-on-surface">{tx.item}</span></td>
                                <td className="px-gutter-lg py-gutter-md"><span className={`inline-flex items-center px-gutter-sm py-gutter-xs rounded-full font-label text-label-md ${tx.method === 'Tunai' ? 'bg-success-container text-on-success-container' : tx.method === 'QRIS' ? 'bg-info-container text-on-info-container' : 'bg-warning-container text-on-warning-container'}`}>{tx.method}</span></td>
                                <td className="px-gutter-lg py-gutter-md text-right"><span className="font-label text-label-lg text-on-surface tabular-nums">{formatCurrency(tx.total)}</span></td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    ) : (
            <div className="p-gutter-xl flex-col items-center justify-center text-center gap-gutter-sm">
              <div className="w-12 h-12 rounded-full bg-surface-container-low flex items-center justify-center text-outline"><span className="material-symbols-outlined text-[24px]" aria-hidden="true">point_of_sale</span></div>
              <h4 className="font-title text-title-md text-on-surface">Belum ada transaksi pada shift ini</h4>
              <p className="font-body text-body-sm text-on-surface-variant max-w-sm">Tekan tombol Catat Penjualan untuk mencatat pesanan pertama.</p>
            </div>
          )}
          <footer className="px-gutter-lg py-gutter-sm border-t border-border-outline-variant flex items-center justify-between text-outline">
            <span className="font-body text-body-sm">{branch} • {active?.slot ?? 'Belum ditetapkan'}</span>
            
          </footer>
                    </section>
                  )}

                  {isOther && (
                    <section aria-label="Transaksi Shift Operator Lain" className="bg-surface-lowest border border-border-outline-variant rounded-md shadow-sm flex flex-col">
                      <header className="p-gutter-lg border-b border-border-outline-variant flex flex-wrap items-center justify-between gap-gutter-sm">
                        <div className="flex flex-col gap-gutter-xs">
                          <h3 className="font-title text-title-lg text-on-surface">Transaksi Terbaru</h3>
                          <p className="font-body text-body-sm text-on-surface-variant">Transaksi milik operator lain</p>
                        </div>
                      </header>
                      <div className="p-gutter-xl flex-col items-center justify-center text-center gap-gutter-sm">
                        <div className="w-12 h-12 rounded-full bg-surface-container-low flex items-center justify-center text-outline"><span className="material-symbols-outlined text-[24px]" aria-hidden="true">lock_person</span></div>
                        <h4 className="font-title text-title-md text-on-surface">Transaksi tidak ditampilkan</h4>
                        <p className="font-body text-body-sm text-on-surface-variant max-w-sm">Shift ini milik operator lain. Kasir hanya dapat melihat transaksi shift milik sendiri.</p>
                      </div>
                    </section>
                  )}
                </main>

      <div className="lg:hidden fixed bottom-0 inset-x-0 z-30 bg-surface-lowest border-t border-border-outline-variant p-gutter-sm px-gutter-md flex items-center justify-between gap-gutter-md">
        <div className="flex flex-col">
          <span className="font-label text-label-md text-on-surface-variant">Shift {active?.slot ?? 'Belum ditetapkan'} • {systemStock === null ? '-' : systemStock} buah</span>
          <span className="font-label text-label-lg text-on-surface tabular-nums">{totalSales === null ? '-' : formatCurrency(totalSales)}</span>
        </div>
        <Button type="button" variant="primary" onClick={() => navigate('/pos')}>
                  <span className="material-symbols-outlined text-[20px]" aria-hidden="true">point_of_sale</span>
                  <span>Catat Penjualan</span>
                </Button>
      </div>
    </div>
  )
}