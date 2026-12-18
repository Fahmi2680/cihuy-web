import { useCallback, useEffect, useState } from 'react'
import { useOutletContext } from 'react-router-dom'
import {
  getQrisReconciliation,
  saveQrisReconciliation,
  type QrisEventsResponse,
  type QrisReconciliation,
  type QrisReconciliationResponse,
  type QrisSaveResponse,
} from '@/api/client'
import { Button, Alert, LoadingSkeleton, EmptyState, StatusBadge } from '@/components/ui'
import { Header } from '@/components/layout/Header'

function formatRupiah(value: number): string {
  return `${value < 0 ? '-' : ''}Rp${Math.abs(value).toLocaleString('id-ID')}`
}

export function QrisReconciliationPage() {
  const context = useOutletContext<{ toggleDrawer: () => void }>()
  const toggleDrawer = context?.toggleDrawer ?? (() => {})
  const [period, setPeriod] = useState(() => new Date().toLocaleDateString('en-CA', { timeZone: 'Asia/Jakarta' }).slice(0, 7))
  const [merchant, setMerchant] = useState('')
  const [note, setNote] = useState('')
  const [items, setItems] = useState<QrisReconciliation[]>([])
  const [events, setEvents] = useState<Array<Record<string, unknown>>>([])
  const [result, setResult] = useState<QrisSaveResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const list = (await getQrisReconciliation({ action: 'list', period })) as QrisReconciliationResponse | null
      if (!list || list.ok !== true) throw new Error('Respons rekonsiliasi tidak lengkap.')
      setItems(list.items)
      const eventRes = (await getQrisReconciliation({ action: 'events', period })) as QrisEventsResponse | null
      if (eventRes && eventRes.ok === true) setEvents(eventRes.items as unknown as Array<Record<string, unknown>>)
      setError(null)
    } catch {
      setError('Gagal memuat rekonsiliasi QRIS.')
    } finally {
      setLoading(false)
    }
  }, [period])

  useEffect(() => { void load() }, [load])

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    setError(null); setNotice(null)
    const merchantValue = Number(merchant)
    if (!/^\d+$/.test(merchant)) { setError('Nominal merchant QRIS harus bilangan bulat tidak negatif.'); return }
    if (!Number.isSafeInteger(merchantValue) || merchantValue < 0) { setError('Nominal merchant QRIS tidak valid.'); return }
    try {
      const res = await saveQrisReconciliation({ period, merchant_qr_total: merchantValue, note: note || undefined })
      if (!res || res.ok !== true) throw new Error('Simpan rekonsiliasi gagal.')
      setResult(res)
      setNotice('Rekonsiliasi disimpan dan dicatat ke audit trail.')
      await load()
    } catch {
      setError('Gagal menyimpan rekonsiliasi QRIS.')
    }
  }

  return (
    <div>
      <Header title="Rekonsiliasi QRIS" onMenuToggle={toggleDrawer} />
      <main className="p-gutter-lg flex flex-col gap-gutter-md max-w-6xl">
        {error && <Alert title="Rekonsiliasi QRIS" variant="error" message={error} dismissible onDismiss={() => setError(null)} />}
        {notice && <Alert title="Simpan berhasil" variant="success" message={notice} dismissible onDismiss={() => setNotice(null)} />}
        {result && <Alert title="Hasil hitung" variant={result.difference === 0 ? 'success' : 'warning'} message={`POS QRIS ${formatRupiah(result.pos_qr_total)} • Merchant ${formatRupiah(result.merchant_qr_total)} • Selisih ${formatRupiah(result.difference)} — ${result.review_status === 'sesuai' ? 'sesuai' : 'perlu peninjauan'}`} />}

        <section className="rounded border border-border-outline-variant bg-surface-low p-gutter-md flex flex-col gap-gutter-sm">
          <h2 className="font-title text-title-lg">Input rekonsiliasi manual</h2>
          <form onSubmit={submit} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-gutter-sm items-end">
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">Periode<input type="month" className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm" value={period} onChange={(e) => setPeriod(e.target.value)} required /></label>
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">Nominal merchant QRIS (Rp)<input inputMode="numeric" className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm" value={merchant} onChange={(e) => setMerchant(e.target.value.replace(/[^\d]/g, ''))} placeholder="0" required /></label>
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm sm:col-span-2">Catatan<input className="min-h-[40px] rounded border border-border-outline-variant bg-surface-lowest px-gutter-sm" value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} placeholder="Catatan operator / bukti" /></label>
            <Button type="submit" variant="primary" size="sm" disabled={loading}>Simpan & hitung selisih</Button>
          </form>
          <p className="font-body text-body-sm text-on-surface-variant">QRIS tetap manual. Selisih non-nol selalu tampil sebagai membutuhkan peninjauan; tanpa threshold bisnis.</p>
        </section>

        {loading ? <LoadingSkeleton rows={6} /> : items.length === 0 ? (
          <EmptyState icon="qr_code_scanner" title="Belum ada rekonsiliasi" description="Simpan data merchant untuk periode ini." />
        ) : (
          <section className="overflow-x-auto rounded border border-border-outline-variant">
            <table className="w-full text-body-sm"><thead className="bg-surface-container-low"><tr className="text-left font-label text-label-md text-on-surface-variant"><th className="p-gutter-sm text-left">Periode</th><th className="p-gutter-sm text-right">POS QRIS</th><th className="p-gutter-sm text-right">Merchant</th><th className="p-gutter-sm text-right">Selisih</th><th className="p-gutter-sm text-left">Status</th><th className="p-gutter-sm text-left">Diperbarui</th></tr></thead><tbody>
              {items.map((item) => <tr key={item.id} className="border-t border-border-outline-variant"><td className="p-gutter-sm">{item.period}</td><td className="p-gutter-sm text-right tabular-nums">{formatRupiah(item.pos_qr_total)}</td><td className="p-gutter-sm text-right tabular-nums">{formatRupiah(item.merchant_qr_total)}</td><td className="p-gutter-sm text-right tabular-nums">{formatRupiah(item.difference)}</td><td className="p-gutter-sm"><StatusBadge variant={item.review_status === 'sesuai' ? 'success' : 'warning'}>{item.review_status === 'sesuai' ? 'Sesuai' : 'Perlu peninjauan'}</StatusBadge></td><td className="p-gutter-sm">{new Date(item.updated_at).toLocaleString('id-ID', { timeZone: 'Asia/Jakarta' })}</td></tr>)}
            </tbody></table>
          </section>
        )}

        <section className="rounded border border-border-outline-variant p-gutter-md flex flex-col gap-gutter-sm">
          <h2 className="font-title text-title-lg">Audit trail</h2>
          {events.length === 0 ? <EmptyState icon="history" title="Belum ada event" description="Tambahkan rekonsiliasi pertama." /> : (
            <ul className="flex flex-col gap-gutter-sm font-body text-body-sm">{events.map((event, idx) => <li key={String(event.id ?? idx)} className="border-b border-border-outline-variant pb-gutter-xs"><strong>{event.action === 'add' ? 'Tambah' : 'Update'}</strong> — {String(event.actor)} • {new Date(String(event.event_at)).toLocaleString('id-ID', { timeZone: 'Asia/Jakarta' })} • selisih {formatRupiah(Number(event.difference ?? 0))}</li>)}</ul>
          )}
        </section>
      </main>
    </div>
  )
}