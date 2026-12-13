// F3-B: Pratinjau & tutup shift (SCR-K-18/19) + rekam selisih (SCR-K-20).
import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  fetchActiveShiftSafe,
  previewClose,
  closeShift,
  type PreviewCloseResponse,
  type CloseResponse,
} from '@/features/f3/api'
import { Button, FormField, IntegerInput, CurrencyInput, Alert, LoadingSkeleton, StatusBadge, SummaryCard } from '@/components/ui'
import { formatCurrency } from '@/types/index'

export function CloseShiftPage() {
  const navigate = useNavigate()
  const [shift, setShift] = useState<number | null>(null)
  const [loading, setLoading] = useState(true)
  const [preview, setPreview] = useState<PreviewCloseResponse | null>(null)
  const [previewLoading, setPreviewLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [physical, setPhysical] = useState<number | null>(0)
  const [expenses, setExpenses] = useState<number | null>(0)
  const [deposit, setDeposit] = useState<number | null>(0)
  const [submitting, setSubmitting] = useState(false)
  const [result, setResult] = useState<CloseResponse | null>(null)
  // Idempotency key per sesi tutup; ulangan dengan kunci sama tidak menutup dua kali.
  const [idemKey] = useState(() => (typeof crypto !== 'undefined' && 'randomUUID' in crypto ? crypto.randomUUID() : `close-${Date.now()}`))

  const load = useCallback(async () => {
    setLoading(true)
    try {
      let active = await fetchActiveShiftSafe()
      for (let i = 0; i < 3 && !active; i++) {
        await new Promise((r) => setTimeout(r, 400))
        active = await fetchActiveShiftSafe()
      }
      setShift(active?.id ?? null)
      if (active) {
        setPreviewLoading(true)
        try {
          const p = await previewClose(active.id)
          setPreview(p)
        } catch {
          setPreview(null)
        } finally {
          setPreviewLoading(false)
        }
      }
    } catch {
      setShift(null)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { void load() }, [load])

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (shift === null || physical === null || expenses === null || deposit === null) {
      setError('Lengkapi semua field.')
      return
    }
    setSubmitting(true)
    setError(null)
    try {
      const res = await closeShift({ shift, physical, expenses, deposit, idempotency_key: idemKey })
      if (!res) {
        setError('Sesi tidak berlaku. Silakan masuk kembali.')
        return
      }
      setResult(res)
      await load()
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Gagal menutup shift.')
    } finally {
      setSubmitting(false)
    }
  }

  if (loading) return <LoadingSkeleton rows={6} />

  return (
    <div className="p-gutter-lg flex flex-col gap-gutter-md max-w-3xl">
      <div className="flex items-center gap-gutter-sm">
        <h1 className="font-headline text-headline-lg">Tutup Shift</h1>
        <StatusBadge variant="info">SCR-K-18/19</StatusBadge>
      </div>

      {result && (
        <Alert
          title="Shift ditutup"
          variant="success"
          message={
            result.phys_diff !== 0
              ? `Expected ${formatCurrency(result.expected)}, selisih kas ${formatCurrency(result.cash_diff)}, selisih stok ${result.phys_diff}. Selisih stok dicatat sebagai pending; stok sistem tidak diubah.`
              : `Expected ${formatCurrency(result.expected)}, selisih kas ${formatCurrency(result.cash_diff)}, selisih stok 0.`
          }
          dismissible
          onDismiss={() => setResult(null)}
        />
      )}
      {error && <Alert title="Gagal menutup shift" variant="error" message={error} dismissible onDismiss={() => setError(null)} />}

      {!result && shift === null && (
        <Alert title="Tidak ada shift aktif" variant="info" message="Buka shift terlebih dahulu sebelum menutup." />
      )}

      {!result && shift !== null && (
        <>
          {previewLoading && <LoadingSkeleton rows={4} />}
          {preview && (
            <section className="flex flex-col gap-gutter-sm rounded border border-border-outline-variant p-gutter-md">
              <h2 className="font-title text-title-lg">Pratinjau Penutupan</h2>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-gutter-sm">
                <SummaryCard label="Kas pembuka" value={formatCurrency(preview.float_cash)} icon="cash" />
                <SummaryCard label="Penjualan tunai" value={formatCurrency(preview.cash_sales)} icon="payments" />
                <SummaryCard label="Penjualan QRIS" value={formatCurrency(preview.qr_sales)} icon="qr_code_2" />
                <SummaryCard label="Pengeluaran" value={formatCurrency(preview.expenses)} icon="receipt_long" />
                <SummaryCard label="Expected kas" value={formatCurrency(preview.expected)} icon="account_balance" variant="info" />
                <SummaryCard label="Stok sistem" value={`${preview.stock} pcs`} icon="inventory_2" />
              </div>
              <p className="font-body text-body-sm text-on-surface-variant">
                QRIS tidak termasuk kas fisik. Expected = kas pembuka + penjualan tunai − pengeluaran.
              </p>
            </section>
          )}
          <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-md">
            <FormField label="Stok fisik akhir (pcs)" required>
              <IntegerInput
                label=""
                value={physical}
                onChange={setPhysical}
                min={0}
                placeholder="0"
                required
                aria-label="Stok fisik akhir"
                data-testid="close-physical"
              />
            </FormField>
            <FormField label="Pengeluaran (Rp)" required>
              <CurrencyInput
                label=""
                value={expenses}
                onChange={setExpenses}
                min={0}
                placeholder="0"
                required
                aria-label="Pengeluaran"
                data-testid="close-expenses"
              />
            </FormField>
            <FormField label="Setoran kas riil (Rp)" required>
              <CurrencyInput
                label=""
                value={deposit}
                onChange={setDeposit}
                min={0}
                placeholder="0"
                required
                aria-label="Setoran kas"
                data-testid="close-deposit"
              />
            </FormField>
            <div className="flex gap-gutter-sm">
              <Button type="submit" variant="primary" loading={submitting} disabled={submitting}>
                Tutup Shift
              </Button>
              <Button type="button" variant="ghost" onClick={() => navigate('/dashboard')}>Batal</Button>
            </div>
          </form>
        </>
      )}

      {result && (
        <Button variant="secondary" onClick={() => navigate('/dashboard')}>Kembali ke Dashboard</Button>
      )}
    </div>
  )
}
