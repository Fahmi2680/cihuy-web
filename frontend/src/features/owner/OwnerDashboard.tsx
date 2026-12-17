/**
 * OwnerDashboard — SCR-O-01 (shift tidak aktif) + SCR-O-02 (shift aktif).
 * All metrics/shift identity come from POST /api/state; report from POST /api/report.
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
import { getState, getReport } from '@/api/client'
import type { PeriodOption } from '@/types/index'
import { periodRequest } from '@/lib/dateHelpers'

type ShiftStatus = 'none' | 'own' | 'other'
type ReportStatus = 'idle' | 'loading' | 'ok' | 'error'

interface Tx {
  code: string
  time: string
  operator: string
  method: string
  total: number
}

interface OwnerDashboardProps {
  operatorName: string
  greetingName?: string
  role: 'owner' | 'kasir'
}

const PERIOD_LABELS: Record<PeriodOption, string> = {
  today: 'Hari Ini', yesterday: 'Kemarin', last7days: '7 Hari Terakhir', thismonth: 'Bulan Ini',
}

export function OwnerDashboard({ operatorName, greetingName, role }: OwnerDashboardProps) {
  const context = useOutletContext<{ toggleDrawer: () => void }>()
  const toggleDrawer = context?.toggleDrawer ?? (() => {})
  const navigate = useNavigate()
  const greeting = `Selamat datang, ${greetingName?.trim() ? greetingName : operatorName}!`
  const [status, setStatus] = useState<'loading' | 'error' | ShiftStatus>('loading')
  const [error, setError] = useState<string | null>(null)
  const [branch, setBranch] = useState('Cabang Plaju')
  const [systemStock, setSystemStock] = useState<number | null>(null)
  const [totalSales, setTotalSales] = useState<number | null>(null)
  const [cashRevenue, setCashRevenue] = useState<number | null>(null)
  const [qrisRevenue, setQrisRevenue] = useState<number | null>(null)
  const [transactionCount, setTransactionCount] = useState<number | null>(null)
  const [recentTransactions, setRecentTransactions] = useState<Tx[]>([])
  const [active, setActive] = useState<{ id: number; slot: string; user: string } | null>(null)
  const [discrepancyCount, setDiscrepancyCount] = useState<number | null>(null)
  const [reportValue, setReportValue] = useState<PeriodOption>('today')
  const [reportStatus, setReportStatus] = useState<ReportStatus>('idle')
  const [reportError, setReportError] = useState<string | null>(null)
  const [report, setReport] = useState<{ period: string; tunai: number; qr: number; total: number; count: number } | null>(null)

  const loadState = async () => {
    try {
      const data = await getState()
      if (!data) { setStatus('error'); setError('Sesi tidak valid. Silakan masuk kembali.'); return }
      setBranch(data.branch || 'Cabang Plaju')
      setSystemStock(data.stock ?? null)
      setActive(data.active ?? null)
      setDiscrepancyCount(typeof data.discrepancy_count === 'number' ? data.discrepancy_count : null)
      if (data.shift_state) { setStatus(data.shift_state); if (data.shift_state === 'none') return }
      else if (!data.active) { setStatus('none'); return }
      else { setStatus(data.active.user === operatorName ? 'own' : 'other') }
      const txs: Tx[] = []
      let total = 0, cash = 0, qr = 0, count = 0
      data.history.forEach((h) => {
        const method = h.qr_sales > 0 && h.cash_sales > 0 ? 'Kombinasi' : h.qr_sales > 0 ? 'QRIS' : 'Tunai'
        const amount = h.cash_sales + h.qr_sales
        total += amount; cash += h.cash_sales; qr += h.qr_sales; count += 1
        txs.push({ code: `TRX-${String(h.id).padStart(4,'0')}`, time: `Slot ${h.slot}`, operator: '-', method, total: amount })
      })
      setTotalSales(total); setCashRevenue(cash); setQrisRevenue(qr); setTransactionCount(count)
      setRecentTransactions(txs)
    } catch (err: any) {
      setStatus('error')
      setError(err?.type === 'UNAUTHENTICATED' ? 'Sesi tidak valid. Silakan masuk kembali.' :
               err?.type === 'BACKEND_UNAVAILABLE' || err?.type === 'NETWORK'
                 ? 'Server tidak dapat dijangkau. Periksa jaringan Wi-Fi toko lalu coba lagi.'
                 : 'Gagal memuat data owner. Coba lagi.')
    }
  }

  const loadReport = async () => {
    if (role !== 'owner') return
    setReportStatus('loading'); setReportError(null)
    try {
      const res = await getReport(periodRequest(reportValue))
      if (!res?.report) { setReportStatus('error'); setReportError('Laporan tidak tersedia dari server.'); return }
      setReport({ period: res.report.period ?? reportValue, tunai: res.report.tunai ?? 0, qr: res.report.qr ?? 0, total: res.report.total ?? 0, count: res.report.count ?? 0 })
      setReportStatus('ok')
    } catch (err: any) {
      setReportStatus('error')
      setReportError(err?.type === 'UNAUTHENTICATED' ? 'Sesi tidak valid. Silakan masuk kembali.' : 'Gagal memuat laporan. Coba lagi.')
    }
  }

  useEffect(() => { loadState(); return () => {} }, [operatorName])
  useEffect(() => { if (role === 'owner') loadReport() }, [reportValue, role])

  const isOther = status === 'other'; const isOwn = status === 'own'; const hasShift = status === 'own' || status === 'other'

  if (status === 'loading') {
    return (
      <div className="w-full max-w-full min-w-0 basis-0 flex-none bg-surface text-on-surface" data-role={role}>
        <Header title={greeting} shiftStatus="inactive" onMenuToggle={toggleDrawer} />
        <main className="flex-1 p-gutter-md sm:p-gutter-lg lg:p-gutter-xl flex flex-col gap-gutter-lg max-w-7xl w-full mx-auto">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-gutter-md">
            {[1,2,3,4,5].map(i => <LoadingSkeleton key={i} rows={3} />)}
          </div>
          <LoadingSkeleton rows={5} className="mt-gutter-lg" />
        </main>
      </div>
    )
  }

  if (status === 'error') {
    return (
      <div className="w-full max-w-full min-w-0 basis-0 flex-none bg-surface text-on-surface" data-role={role}>
        <Header title={greeting} shiftStatus="inactive" onMenuToggle={toggleDrawer} />
        <main className="flex-1 p-gutter-md sm:p-gutter-lg lg:p-gutter-xl flex flex-col gap-gutter-lg max-w-7xl w-full mx-auto">
          <div className="p-gutter-xl flex-col items-center justify-center text-center gap-gutter-md">
            <div className="w-12 h-12 rounded-full bg-error-container text-on-error-container flex items-center justify-center"><span className="material-symbols-outlined text-[24px]" aria-hidden="true">error</span></div>
            <h4 className="font-title text-title-md text-on-surface">Gagal memuat data owner</h4>
            <p className="font-body text-body-sm text-on-surface-variant max-w-sm">{error}</p>
            <Button type="button" variant="primary" onClick={() => window.location.reload()}>Muat Ulang</Button>
          </div>
        </main>
      </div>
    )
  }

  return (
    <div className="w-full max-w-full min-w-0 basis-0 flex-none bg-surface text-on-surface" data-role={role}>
      <Header title={greeting} shiftStatus={isOwn ? 'active' : isOther ? 'other' : 'inactive'} onMenuToggle={toggleDrawer} />
      <main className="flex-1 p-gutter-md sm:p-gutter-lg lg:p-gutter-xl flex flex-col gap-gutter-lg max-w-7xl w-full mx-auto">
        {role === 'owner' && (
        <section className="flex flex-col sm:flex-row sm:items-center justify-between gap-gutter-md">
          <div className="flex flex-col gap-gutter-xs">
            <span className="font-label text-label-md text-on-surface-variant">Filter Periode Laporan</span>
            <div className="flex flex-wrap gap-gutter-xs">
              {('today' as PeriodOption, ['today','yesterday','last7days','thismonth'] as const).map((value) => (
                <button key={value} type="button" onClick={() => setReportValue(value)} className={`px-gutter-sm py-gutter-xs rounded border border-border-outline-variant font-label text-label-md transition-colors ${reportValue === value ? 'bg-primary text-on-primary' : 'text-on-surface-variant hover:bg-surface-container-low'}`}>{PERIOD_LABELS[value]}</button>
              ))}
            </div>
          </div>
          <span className="font-mono text-mono-md text-outline">{reportStatus === 'loading' ? 'Memuat...' : reportStatus === 'error' ? 'Laporan tidak tersedia' : `Diperbarui ${new Date().toLocaleTimeString('id-ID', { timeZone: 'Asia/Jakarta', hour: '2-digit', minute: '2-digit' })} WIB`}</span>
        </section>
      )}

      {!hasShift && (
        <section className="bg-surface-lowest border border-border-outline-variant rounded-md p-gutter-lg shadow-sm flex flex-col gap-gutter-md">
          <div className="flex items-start gap-gutter-md">
            <div className="w-11 h-11 rounded-md bg-warning-container text-on-warning-container flex items-center justify-center shrink-0"><span className="material-symbols-outlined text-[22px]" aria-hidden="true">schedule</span></div>
            <div className="flex flex-col gap-gutter-xs">
              <div className="flex flex-wrap items-center gap-gutter-sm">
                <h2 className="font-title text-title-lg text-on-surface">Status Shift: Belum Ada Shift Aktif</h2>
                <StatusBadge variant="warning">Belum dibuka</StatusBadge>
              </div>
              <p className="font-body text-body-md text-on-surface-variant">Belum ada shift yang dibuka di Cabang {branch}. Shift harus dibuka terlebih dahulu sebelum transaksi dapat dicatat.</p>
            </div>
          </div>
          <Button type="button" variant="primary" onClick={() => navigate('/inventory/open')}>
            <span className="material-symbols-outlined text-[20px] text-on-surface-variant" aria-hidden="true">play_arrow</span>
            <span>Buka Shift</span>
          </Button>
        </section>
      )}

      {isOther && (
        <section className="bg-surface-lowest border border-border-outline-variant rounded-md p-gutter-lg shadow-sm flex flex-col gap-gutter-md">
          <div className="flex items-start gap-gutter-md">
            <div className="w-11 h-11 rounded-md bg-info-container text-on-info-container flex items-center justify-center shrink-0"><span className="material-symbols-outlined text-[22px]" aria-hidden="true">lock_person</span></div>
            <div className="flex flex-col gap-gutter-xs">
              <div className="flex flex-wrap items-center gap-gutter-sm">
                <h2 className="font-title text-title-lg text-on-surface">Shift Aktif: {active?.user ?? 'Operator lain'}</h2>
                <StatusBadge variant="info">Operator Lain</StatusBadge>
              </div>
              <p className="font-body text-body-md text-on-surface-variant">Shift sedang berjalan. Anda tidak dapat membuka shift baru, namun seluruh menu manajemen tetap aktif.</p>
            </div>
          </div>
        </section>
      )}

      {isOwn && (
        <section className="bg-surface-lowest border border-border-outline-variant rounded-md p-gutter-lg shadow-sm flex flex-col gap-gutter-md">
          <div className="flex items-start gap-gutter-md">
            <div className="w-11 h-11 rounded-md bg-success-container text-on-success-container flex items-center justify-center shrink-0"><span className="material-symbols-outlined text-[22px]" aria-hidden="true">check_circle</span></div>
            <div className="flex flex-col gap-gutter-xs min-w-0">
                          <div className="flex flex-wrap items-center gap-gutter-sm">
                            <h2 className="font-title text-title-lg text-on-surface">Shift Aktif (Milik Owner)</h2>
                            <StatusBadge variant="success">Shift Aktif</StatusBadge>
                          </div>
                          <p className="font-body text-body-md text-on-surface-variant min-w-0 max-w-full">
                            Dijalankan oleh Owner <span className="block min-w-0 max-w-full truncate" title={operatorName}>{operatorName}</span> di Cabang {branch}.
                          </p>
                        </div>
          </div>
          <div className="flex flex-wrap items-center gap-gutter-sm">
            <Button type="button" variant="primary" onClick={() => navigate('/pos')}><span className="material-symbols-outlined text-[22px]" aria-hidden="true">point_of_sale</span><span>Catat Penjualan</span></Button>
            <Button type="button" variant="secondary" onClick={() => navigate('/inventory/delivery')}><span className="material-symbols-outlined text-[20px] text-on-surface-variant" aria-hidden="true">inventory_2</span><span>Terima Kiriman Stok</span></Button>
            <Button type="button" variant="outline" onClick={() => navigate('/inventory/close')}><span className="material-symbols-outlined text-[20px] text-on-surface-variant" aria-hidden="true">lock_clock</span><span>Tutup Shift</span></Button>
          </div>
        </section>
      )}

      <section aria-label="Metrik Utama Bisnis" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-gutter-md">
        <SummaryCard label="Total Penjualan" value={totalSales === null ? 'Tidak tersedia' : formatCurrency(totalSales)} icon="payments" subtext="Periode saat ini" />
        <SummaryCard label="Pendapatan Tunai" value={cashRevenue === null ? 'Tidak tersedia' : formatCurrency(cashRevenue)} icon="universal_currency_alt" subtext="Tunai dari transaksi" />
        <SummaryCard label="Pendapatan QRIS" value={qrisRevenue === null ? 'Tidak tersedia' : formatCurrency(qrisRevenue)} icon="qr_code_2" subtext="QRIS dari transaksi" />
        <SummaryCard label="Jumlah Transaksi" value={transactionCount === null ? 'Tidak tersedia' : `${transactionCount} transaksi`} icon="receipt_long" subtext={!hasShift || !active ? 'Belum ada shift hari ini' : `Shift ${active.slot} berjalan`} />
        <SummaryCard label="Stok Tersedia" value={systemStock === null ? 'Tidak tersedia' : `${systemStock} buah`} icon="inventory_2" subtext="Cabang Plaju • Siap jual" />
        <SummaryCard label="Selisih Pending" value={discrepancyCount === null ? 'Tidak tersedia' : `${discrepancyCount}`} icon="warning" subtext="Temuan menunggu review owner" />
      </section>
      {role === 'owner' && (
        <>
          <section className="grid grid-cols-1 lg:grid-cols-3 gap-gutter-md items-stretch">
            <article className="lg:col-span-2 bg-surface-lowest border border-border-outline-variant rounded-md p-gutter-lg flex flex-col gap-gutter-md">
              <header className="flex flex-wrap items-center justify-between gap-gutter-sm">
                <div className="flex flex-col gap-gutter-xs">
                  <h2 className="font-title text-title-lg text-on-surface">Tren Penjualan 7 Hari Terakhir</h2>
                  <p className="font-body text-body-sm text-on-surface-variant">Total penjualan harian Cabang Plaju (Rupiah • data dari server)</p>
                </div>
                <span className="font-label text-label-md text-on-surface-variant">Periode Saat Ini</span>
              </header>
              <div className="w-full pt-gutter-sm"><p className="font-body text-body-sm text-on-surface-variant">Grafik tren tersedia pada fitur Laporan (F6).</p></div>
            </article>
            <article className="bg-surface-lowest border border-border-outline-variant rounded-md p-gutter-lg flex flex-col justify-between gap-gutter-md">
              <header className="flex flex-col gap-gutter-xs">
                <h2 className="font-title text-title-lg text-on-surface">Metode Pembayaran</h2>
                <p className="font-body text-body-sm text-on-surface-variant">{hasShift ? 'Distribusi transaksi shift aktif' : 'Belum ada transaksi'}</p>
              </header>
              <div className="flex flex-col gap-gutter-md">
                <div className="flex flex-col gap-gutter-xs">
                  <div className="flex items-center justify-between"><span className="font-label text-label-lg text-on-surface">Tunai</span><span className="font-label text-label-lg text-on-surface tabular-nums">{cashRevenue === null ? 'Tidak tersedia' : formatCurrency(cashRevenue)}</span></div>
                  <div className="w-full h-2.5 rounded-full bg-surface-container-low overflow-hidden"><div className="h-full bg-success rounded-full" style={{ width: totalSales && totalSales > 0 ? `${Math.round(cashRevenue! / totalSales * 100)}%` : '0%' }} /></div>
                  <span className="font-body text-body-sm text-on-surface-variant tabular-nums">{transactionCount && transactionCount > 0 ? `${Math.round(cashRevenue! / Math.max(totalSales ?? 1, 1) * 100)}% transaksi` : '0 transaksi (0% transaksi)'}</span>
                </div>
                <div className="flex flex-col gap-gutter-xs">
                  <div className="flex items-center justify-between"><span className="font-label text-label-lg text-on-surface">QRIS</span><span className="font-label text-label-lg text-on-surface tabular-nums">{qrisRevenue === null ? 'Tidak tersedia' : formatCurrency(qrisRevenue)}</span></div>
                  <div className="w-full h-2.5 rounded-full bg-surface-container-low overflow-hidden"><div className="h-full bg-info rounded-full" style={{ width: totalSales && totalSales > 0 ? `${Math.round(qrisRevenue! / totalSales * 100)}%` : '0%' }} /></div>
                  <span className="font-body text-body-sm text-on-surface-variant tabular-nums">{transactionCount && transactionCount > 0 ? `${Math.round(qrisRevenue! / Math.max(totalSales ?? 1, 1) * 100)}% transaksi` : '0 transaksi (0% transaksi)'}</span>
                </div>
                <div className="flex flex-col gap-gutter-xs">
                  <div className="flex items-center justify-between gap-gutter-xs"><span className="font-label text-label-lg text-on-surface">Kombinasi</span><span className="font-label text-label-lg text-on-surface text-outline">Tidak tersedia</span></div>
                  <div className="w-full h-2.5 rounded-full bg-surface-container-low overflow-hidden"><div className="h-full bg-warning rounded-full" style={{ width: '0%' }} /></div>
                  <span className="font-body text-body-sm text-on-surface-variant tabular-nums">Gabungan tidak dihitung ganda</span>
                </div>
              </div>
              <footer className="pt-gutter-sm border-t border-border-outline-variant flex items-center justify-between">
                <span className="font-body text-body-sm text-on-surface-variant">Rekonsiliasi QRIS</span>
                <span className="min-h-[44px] inline-flex items-center font-label text-label-md text-outline pointer-events-none" aria-disabled="true"><span>Lihat Detail</span> <span className="text-[10px] ml-1">Belum Tersedia</span></span>
              </footer>
            </article>
          </section>
          <section className="flex flex-col gap-gutter-md">
            <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
              <h2 className="font-title text-title-lg text-on-surface">Laporan {PERIOD_LABELS[reportValue]}</h2>
              
            </div>
            {reportStatus === 'error' && (
              <div className="rounded bg-error-container p-gutter-md text-on-error-container">{reportError}</div>
            )}
            {report && (
              <div className="bg-surface-lowest border border-border-outline-variant rounded-md p-gutter-lg flex flex-col gap-gutter-md">
                <div className="grid grid-cols-1 sm:grid-cols-4 gap-gutter-md">
                  <SummaryCard label="Total" value={formatCurrency(report.total)} icon="payments" subtext={`${report.count} transaksi`} />
                  <SummaryCard label="Tunai" value={formatCurrency(report.tunai)} icon="universal_currency_alt" subtext="Laporan server" />
                  <SummaryCard label="QRIS" value={formatCurrency(report.qr)} icon="qr_code_2" subtext="Laporan server" />
                  <SummaryCard label="Periode" value={report.period} icon="calendar_month" subtext="POST /api/report" />
                </div>
              </div>
            )}
            {!report && reportStatus === 'idle' && (
              <div className="bg-surface-lowest border border-border-outline-variant rounded-md p-gutter-lg flex flex-col gap-gutter-md text-center"><p className="font-body text-body-sm text-on-surface-variant">Pilih periode untuk memuat laporan.</p></div>
            )}
          </section>
          <section className="bg-surface-lowest border border-border-outline-variant rounded-md shadow-sm flex flex-col">
            <header className="p-gutter-lg border-b border-border-outline-variant flex flex-wrap items-center justify-between gap-gutter-sm">
              <div className="flex flex-col gap-gutter-xs">
                <h2 className="font-title text-title-lg text-on-surface">Transaksi Terbaru</h2>
                <p className="font-body text-body-sm text-on-surface-variant">Daftar transaksi terakhir di Cabang {branch}</p>
              </div>
              
            </header>
            {recentTransactions.length > 0 ? (
              <div className="w-full overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead className="bg-surface-container-low border-b border-border-outline-variant">
                    <tr>
                      <th scope="col" className="px-gutter-lg py-gutter-sm text-on-surface-variant"><span className="font-label text-label-md">Kode</span></th>
                      <th scope="col" className="px-gutter-lg py-gutter-sm text-on-surface-variant"><span className="font-label text-label-md">Kasir & Shift</span></th>
                      <th scope="col" className="px-gutter-lg py-gutter-sm text-on-surface-variant"><span className="font-label text-label-md">Waktu</span></th>
                      <th scope="col" className="px-gutter-lg py-gutter-sm text-on-surface-variant"><span className="font-label text-label-md">Metode</span></th>
                      <th scope="col" className="px-gutter-lg py-gutter-sm text-on-surface-variant text-right"><span className="font-label text-label-md">Total</span></th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border-outline-variant">
                    {recentTransactions.map(tx => (
                      <tr key={tx.code} className="hover:bg-surface-container-low transition-colors duration-state-change">
                        <td className="px-gutter-lg py-gutter-md"><span className="font-mono text-mono-md text-on-surface">{tx.code}</span></td>
                        <td className="px-gutter-lg py-gutter-md"><span className="font-body text-body-md text-on-surface">{tx.operator}</span> <span className="font-mono text-mono-sm text-on-surface-variant">({tx.time})</span></td>
                        <td className="px-gutter-lg py-gutter-md text-right"><span className="font-body text-body-md text-on-surface-variant tabular-nums">{formatCurrency(tx.total)}</span></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="p-gutter-xl flex-col items-center justify-center text-center gap-gutter-sm">
                <div className="w-12 h-12 rounded-full bg-surface-container-low flex items-center justify-center text-outline"><span className="material-symbols-outlined text-[24px]" aria-hidden="true">receipt_long</span></div>
                <h3 className="font-title text-title-md text-on-surface">Belum ada transaksi pada periode ini</h3>
                <p className="font-body text-body-sm text-on-surface-variant max-w-sm">Transaksi akan tercatat otomatis setelah shift dibuka dan kasir mulai melayani pesanan.</p>
              </div>
            )}
          </section>
        </>
      )}

      </main>
      <div className="lg:hidden fixed bottom-0 inset-x-0 z-30 bg-surface-lowest border-t border-border-outline-variant p-gutter-sm px-gutter-md flex items-center justify-between gap-gutter-md">
        <div className="flex flex-col">
          <span className="font-label text-label-md text-on-surface-variant">Shift {active?.slot ?? 'Belum ditetapkan'} • {systemStock === null ? '-' : systemStock} buah</span>
          <span className="font-label text-label-lg text-on-surface tabular-nums">{totalSales === null ? '-' : formatCurrency(totalSales)}</span>
        </div>
        {isOwn && (
          <Button type="button" variant="primary" onClick={() => navigate('/pos')}>
                      <span className="material-symbols-outlined text-[20px]" aria-hidden="true">point_of_sale</span>
                      <span>Catat Penjualan</span>
                    </Button>
        )}
      </div>
    </div>
  )
}