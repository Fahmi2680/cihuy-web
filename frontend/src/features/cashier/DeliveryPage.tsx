// F3-B: Terima kiriman stok + riwayat mutasi (AUD-07/AUD-09/AUD-10).
import { useCallback, useEffect, useState } from 'react'
import { useNavigate, useOutletContext } from 'react-router-dom'
import {
  receiveDelivery,
  listStockMovements,
  type DeliveryResponse,
  type StockMovementItem,
} from '@/features/f3/api'
import { isApiError } from '@/api/client'
import { fetchShiftState, type ShiftStateKind } from '@/features/f3/activeShift'
import { Button, FormField, IntegerInput, TextInput, Alert, LoadingSkeleton, StatusBadge, EmptyState } from '@/components/ui'
import { Header } from '@/components/layout/Header'

export function DeliveryPage() {
  const navigate = useNavigate()
  const context = useOutletContext<{ toggleDrawer: () => void }>()
  const toggleDrawer = context?.toggleDrawer ?? (() => {})
  const [kind, setKind] = useState<ShiftStateKind | 'loading'>('loading')
  const [shiftId, setShiftId] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [qty, setQty] = useState<number | null>(0)
  const [ref, setRef] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [uncertain, setUncertain] = useState(false)
  const [result, setResult] = useState<DeliveryResponse | null>(null)
  const [movements, setMovements] = useState<StockMovementItem[]>([])

  const load = useCallback(async () => {
    setKind('loading')
    const state = await fetchShiftState()
    setKind(state.kind)
    setShiftId(state.kind === 'own' ? state.active?.id ?? null : null)
    if (state.kind !== 'unavailable') setUncertain(false)
    try {
      const res = await listStockMovements(20)
      setMovements(res?.stock_movement ?? [])
    } catch {
      setMovements([])
    }
  }, [])

  useEffect(() => { void load() }, [load])

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (kind !== 'own' || shiftId === null || qty === null) {
      setError('Tidak ada shift aktif milik Anda.')
      return
    }
    setSubmitting(true)
    setError(null)
    try {
      const res = await receiveDelivery({ shift: shiftId, qty, ref: ref.trim() })
      if (!res) {
        setError('Sesi tidak berlaku. Silakan masuk kembali.')
        return
      }
      setResult(res)
      setQty(0)
      setRef('')
      await load()
    } catch (e) {
      if (isApiError(e) && e.type === 'BACKEND_UNAVAILABLE') {
        setUncertain(true)
        setError(`Hasil kiriman ${ref.trim()} belum pasti. Nomor referensi dan jumlah dipertahankan; periksa status server sebelum mengirim ulang.`)
      } else {
        setError(e instanceof Error ? e.message : 'Gagal menerima kiriman.')
      }
    } finally {
      setSubmitting(false)
    }
  }

  if (kind === 'loading') {
    return (
      <div>
        <Header title="Terima Kiriman Stok" onMenuToggle={toggleDrawer} />
        <main className="p-gutter-lg"><LoadingSkeleton rows={6} /></main>
      </div>
    )
  }

  return (
    <div>
      <Header title="Terima Kiriman Stok" shiftStatus={kind === 'own' ? 'active' : kind === 'other' ? 'other' : 'inactive'} onMenuToggle={toggleDrawer} />
      <main className="p-gutter-lg flex flex-col gap-gutter-md max-w-3xl">
        {kind === 'unavailable' && (
          <>
            <Alert title="Status shift tidak dapat dimuat" variant="warning" message="Formulir kiriman tidak ditampilkan karena status server belum pasti." />
            <Button type="button" variant="primary" onClick={() => void load()}>Periksa Status Server</Button>
          </>
        )}
        {kind === 'none' && (
          <EmptyState icon="lock_clock" title="Tidak ada shift aktif" description="Buka shift terlebih dahulu untuk menerima kiriman stok." />
        )}
        {kind === 'other' && (
          <Alert title="Shift milik operator lain" variant="info" message="Kiriman hanya dapat diterima pada shift aktif milik akun ini." />
        )}
        {kind === 'own' && (
          <>
            {result && (
              <Alert
                title={result.duplicate ? 'Kiriman sudah tercatat (idempoten)' : 'Kiriman diterima'}
                variant={result.duplicate ? 'warning' : 'success'}
                message={`Stok sistem sekarang: ${result.stock} pcs.`}
                dismissible
                onDismiss={() => setResult(null)}
              />
            )}
            {error && <Alert title="Gagal menerima kiriman" variant="error" message={error} dismissible onDismiss={() => setError(null)} />}
            {uncertain && (
              <Alert title="Hasil belum pasti" variant="warning" message="Nomor referensi dan jumlah yang dikirim dipertahankan. Periksa status server; jangan mengirim ulang sampai jelas." />
            )}
            <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-md">
              <FormField label="Nomor kiriman (ref)" required>
                <TextInput
                  label=""
                  value={ref}
                  onChange={(e) => setRef(e.target.value)}
                  placeholder="Contoh: SUPPLIES-1"
                  required
                  aria-label="Nomor kiriman"
                  maxLength={48} data-testid="delivery-ref"
                />
              </FormField>
              <FormField label="Jumlah diterima (pcs)" required>
                <IntegerInput
                  label=""
                  value={qty}
                  onChange={setQty}
                  min={1}
                  placeholder="1"
                  required
                  aria-label="Jumlah kiriman"
                  data-testid="delivery-qty"
                />
              </FormField>
              {uncertain ? (
                <Button type="button" variant="primary" onClick={() => void load()}>Periksa Status Server</Button>
              ) : (
                <div className="flex gap-gutter-sm">
                  <Button type="submit" variant="primary" loading={submitting} disabled={submitting}>Terima Kiriman</Button>
                  <Button type="button" variant="ghost" onClick={() => navigate('/dashboard')}>Batal</Button>
                </div>
              )}
            </form>
          </>
        )}
        <section className="flex flex-col gap-gutter-sm">
          <h2 className="font-title text-title-lg">Riwayat Mutasi Stok Terbaru</h2>
          {movements.length === 0 ? (
            <EmptyState icon="inventory_2" title="Belum ada mutasi" description="Mutasi stok akan muncul di sini." />
          ) : (
            <ul className="flex flex-col gap-gutter-xs">
              {movements.map((m) => (
                <li key={m.id} className="flex flex-wrap items-center justify-between gap-gutter-sm rounded border border-border-outline-variant px-gutter-md py-gutter-sm">
                  <span className="font-body text-body-md">
                    {m.type === 'masuk' ? 'Masuk' : 'Keluar'} · {m.quantity} pcs · {m.actor}
                    {m.reference_id ? ` · ref ${m.reference_id}` : ''}
                  </span>
                  <StatusBadge variant={m.type === 'masuk' ? 'success' : 'neutral'}>{m.reason ?? m.type}</StatusBadge>
                </li>
              ))}
            </ul>
          )}
        </section>
      </main>
    </div>
  )
}
