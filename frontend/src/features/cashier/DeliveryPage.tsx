// F3-B: Terima kiriman stok (SCR-K-17) + riwayat mutasi.
import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  fetchActiveShiftSafe,
  receiveDelivery,
  listStockMovements,
  type DeliveryResponse,
  type StockMovementItem,
} from '@/features/f3/api'
import { Button, FormField, IntegerInput, TextInput, Alert, LoadingSkeleton, StatusBadge, EmptyState } from '@/components/ui'

export function DeliveryPage() {
  const navigate = useNavigate()
  const [shift, setShift] = useState<number | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [qty, setQty] = useState<number | null>(0)
  const [ref, setRef] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [result, setResult] = useState<DeliveryResponse | null>(null)
  const [movements, setMovements] = useState<StockMovementItem[]>([])

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const active = await fetchActiveShiftSafe()
      setShift(active?.id ?? null)
      const res = await listStockMovements(20)
      setMovements(res?.stock_movement ?? [])
    } catch {
      setError('Gagal memuat data.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { void load() }, [load])

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (shift === null || qty === null) {
      setError('Tidak ada shift aktif milik Anda.')
      return
    }
    setSubmitting(true)
    setError(null)
    try {
      const res = await receiveDelivery({ shift, qty, ref: ref.trim() })
      if (!res) {
        setError('Sesi tidak berlaku. Silakan masuk kembali.')
        return
      }
      setResult(res)
      setQty(0)
      setRef('')
      await load()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Gagal menerima kiriman.')
    } finally {
      setSubmitting(false)
    }
  }

  if (loading) return <LoadingSkeleton rows={6} />

  return (
    <div className="p-gutter-lg flex flex-col gap-gutter-md max-w-3xl">
      <div className="flex items-center gap-gutter-sm">
        <h1 className="font-headline text-headline-lg">Terima Kiriman Stok</h1>
        <StatusBadge variant="info">SCR-K-17</StatusBadge>
      </div>

      {shift === null ? (
        <EmptyState
          icon="lock_clock"
          title="Tidak ada shift aktif"
          description="Buka shift terlebih dahulu untuk menerima kiriman stok."
        />
      ) : (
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

          <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-md">
            <FormField label="Nomir kiriman (ref)" required>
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
            <div className="flex gap-gutter-sm">
              <Button type="submit" variant="primary" loading={submitting} disabled={submitting}>
                Terima Kiriman
              </Button>
              <Button type="button" variant="ghost" onClick={() => navigate('/dashboard')}>Batal</Button>
            </div>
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
              <li key={m.id} className="flex items-center justify-between gap-gutter-sm rounded border border-border-outline-variant px-gutter-md py-gutter-sm">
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
    </div>
  )
}
