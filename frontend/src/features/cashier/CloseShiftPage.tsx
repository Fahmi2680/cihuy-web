// F3-B: Pratinjau & tutup shift + rekam selisih (AUD-01/AUD-02/AUD-09/AUD-10).
import { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate, useOutletContext } from 'react-router-dom'
import {
  previewClose,
  closeShift,
  type PreviewCloseResponse,
  type CloseResponse,
} from '@/features/f3/api'
import { isApiError } from '@/api/client'
import { fetchShiftState, type ShiftStateKind } from '@/features/f3/activeShift'
import { Button, FormField, IntegerInput, CurrencyInput, TextInput, Alert, LoadingSkeleton, SummaryCard, ConfirmationDialog } from '@/components/ui'
import { Header } from '@/components/layout/Header'
import { formatCurrency } from '@/types/index'

export function CloseShiftPage() {
  const navigate = useNavigate()
  const context = useOutletContext<{ toggleDrawer: () => void }>()
  const toggleDrawer = context?.toggleDrawer ?? (() => {})
  const [kind, setKind] = useState<ShiftStateKind | 'loading'>('loading')
  const [shiftId, setShiftId] = useState<number | null>(null)
  const [preview, setPreview] = useState<PreviewCloseResponse | null>(null)
  const [previewStale, setPreviewStale] = useState(true)
  const [previewLoading, setPreviewLoading] = useState(false)
  const [previewError, setPreviewError] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [physical, setPhysical] = useState<number | null>(0)
  const [expenses, setExpenses] = useState<number | null>(0)
  const [deposit, setDeposit] = useState<number | null>(0)
  const [reason, setReason] = useState('')
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [uncertain, setUncertain] = useState(false)
  const [result, setResult] = useState<CloseResponse | null>(null)
  const [idemKey] = useState(() => (typeof crypto !== 'undefined' && 'randomUUID' in crypto ? crypto.randomUUID() : `close-${Date.now()}`))

  const loadPreview = useCallback(async (id: number, exp: number | null) => {
    setPreviewLoading(true)
    setPreviewError(null)
    try {
      const p = await previewClose(id, exp ?? undefined)
      if (!p) {
        setPreview(null)
        setPreviewStale(true)
        setPreviewError('Pratinjau tidak tersedia. Perbarui pratinjau sebelum menutup shift.')
        return
      }
      setPreview(p)
      setPreviewStale(false)
    } catch {
      setPreview(null)
      setPreviewStale(true)
      setPreviewError('Pratinjau gagal dimuat. Formulir tutup shift dinonaktifkan sampai pratinjau tersedia.')
    } finally {
      setPreviewLoading(false)
    }
  }, [])

  const load = useCallback(async () => {
    setKind('loading')
    const state = await fetchShiftState()
    setKind(state.kind)
    if (state.kind !== 'unavailable') setUncertain(false)
    if (state.kind === 'own' && state.active) {
      setShiftId(state.active.id)
      await loadPreview(state.active.id, expenses)
    } else {
      setShiftId(null)
      setPreview(null)
      setPreviewStale(true)
    }
    // expenses adalah snapshot awal pratinjau; perubahan setelahnya menandai stale.
  }, [loadPreview])

  useEffect(() => { void load() }, [load])

  const expectedLive = useMemo(() => {
    if (!preview || expenses === null) return null
    return preview.float_cash + preview.cash_sales - expenses
  }, [preview, expenses])
  const physDiff = useMemo(() => {
    if (!preview || physical === null) return null
    return physical - preview.stock
  }, [preview, physical])
  const cashDiff = useMemo(() => {
    if (expectedLive === null || deposit === null) return null
    return deposit - expectedLive
  }, [expectedLive, deposit])
  const reasonRequired = (physDiff !== null && physDiff !== 0) || (cashDiff !== null && cashDiff !== 0)
  const previewUsable = preview !== null && !previewStale && expenses !== null && preview.expenses === expenses

  const handleExpensesChange = (value: number | null) => {
    setExpenses(value)
    setPreviewStale(true)
  }

  const handleRequestClose = (event: React.FormEvent) => {
    event.preventDefault()
    if (kind !== 'own' || shiftId === null || physical === null || expenses === null || deposit === null) {
      setError('Lengkapi semua field.')
      return
    }
    if (!previewUsable) {
      setError('Pratinjau kedaluwarsa atau tidak tersedia. Perbarui pratinjau terlebih dahulu.')
      return
    }
    if (reasonRequired && !reason.trim()) {
      setError('Alasan wajib diisi bila ada selisih stok atau kas.')
      return
    }
    setError(null)
    setConfirmOpen(true)
  }

  const handleConfirmClose = async () => {
    if (shiftId === null || physical === null || expenses === null || deposit === null || !preview || expectedLive === null) return
    setSubmitting(true)
    setError(null)
    try {
      const res = await closeShift({
        shift: shiftId,
        physical,
        expenses,
        deposit,
        idempotency_key: idemKey,
        reason: reason.trim() ? reason.trim() : undefined,
        preview_expected: expectedLive,
        preview_stock: preview.stock,
      })
      setConfirmOpen(false)
      if (!res) {
        setError('Sesi tidak berlaku. Silakan masuk kembali.')
        return
      }
      setResult(res)
      await load()
    } catch (e) {
      setConfirmOpen(false)
      if (isApiError(e) && e.type === 'BACKEND_UNAVAILABLE') {
        setUncertain(true)
        setError('Hasil penutupan shift belum pasti. Data yang Anda isi dipertahankan; periksa status server sebelum mengirim ulang.')
      } else {
        setError(e instanceof Error ? e.message : 'Gagal menutup shift.')
      }
    } finally {
      setSubmitting(false)
    }
  }

  if (kind === 'loading') {
    return (
      <div>
        <Header title="Tutup Shift" onMenuToggle={toggleDrawer} />
        <main className="p-gutter-lg"><LoadingSkeleton rows={6} /></main>
      </div>
    )
  }

  const confirmMessage = preview && expectedLive !== null
    ? `Kas pembuka ${formatCurrency(preview.float_cash)} + penjualan tunai ${formatCurrency(preview.cash_sales)} − pengeluaran ${formatCurrency(expenses ?? 0)} = expected ${formatCurrency(expectedLive)}. Setoran Anda ${formatCurrency(deposit ?? 0)} (selisih kas ${formatCurrency(cashDiff ?? 0)}). Stok sistem ${preview.stock} pcs, stok fisik ${physical ?? 0} pcs (selisih stok ${physDiff ?? 0}).${
        reasonRequired ? ` Alasan selisih: "${reason.trim()}". Selisih dicatat sebagai temuan pending; stok sistem tidak diubah otomatis.` : ''
      }`
    : 'Pratinjau belum tersedia.'

  return (
    <div>
      <Header title="Tutup Shift" shiftStatus={kind === 'own' ? 'active' : kind === 'other' ? 'other' : 'inactive'} onMenuToggle={toggleDrawer} />
      <main className="p-gutter-lg flex flex-col gap-gutter-md max-w-3xl">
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
        {uncertain && (
          <Alert title="Hasil belum pasti" variant="warning" message="Periksa status server terlebih dahulu; jangan mengirim ulang sampai status jelas." />
        )}

        {kind === 'unavailable' && (
          <>
            <Alert title="Status shift tidak dapat dimuat" variant="warning" message="Formulir penutupan tidak ditampilkan karena status server belum pasti." />
            <Button type="button" variant="primary" onClick={() => void load()}>Periksa Status Server</Button>
          </>
        )}
        {kind === 'none' && !result && (
          <Alert title="Tidak ada shift aktif" variant="info" message="Buka shift terlebih dahulu sebelum menutup." />
        )}
        {kind === 'other' && (
          <Alert title="Shift milik operator lain" variant="info" message="Hanya pemilik shift yang dapat menutup shift ini." />
        )}

        {kind === 'own' && !result && (
          <>
            {previewLoading && <LoadingSkeleton rows={4} />}
            {previewError && <Alert title="Pratinjau tidak tersedia" variant="error" message={previewError} />}
            {previewStale && preview && (
              <Alert title="Pratinjau kedaluwarsa" variant="warning" message="Pengeluaran berubah sejak pratinjau dibuat. Perbarui pratinjau sebelum melanjutkan." />
            )}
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
                <Button type="button" variant="outline" onClick={() => shiftId !== null && void loadPreview(shiftId, expenses)} disabled={previewLoading || expenses === null}>
                  Perbarui Pratinjau
                </Button>
              </section>
            )}
            <form onSubmit={handleRequestClose} className="flex flex-col gap-gutter-md">
              <FormField label="Stok fisik akhir (pcs)" required>
                <IntegerInput label="" value={physical} onChange={setPhysical} min={0} placeholder="0" required aria-label="Stok fisik akhir" data-testid="close-physical" />
              </FormField>
              <FormField label="Pengeluaran (Rp)" required>
                <CurrencyInput label="" value={expenses} onChange={handleExpensesChange} min={0} placeholder="0" required aria-label="Pengeluaran" data-testid="close-expenses" />
              </FormField>
              <FormField label="Setoran kas riil (Rp)" required>
                <CurrencyInput label="" value={deposit} onChange={setDeposit} min={0} placeholder="0" required aria-label="Setoran kas" data-testid="close-deposit" />
              </FormField>
              {preview && physDiff !== null && (
                <p className="font-body text-body-sm text-on-surface-variant" data-testid="close-phys-diff">
                  Stok sistem {preview.stock} pcs · Stok fisik {physical ?? 0} pcs · Selisih stok {physDiff}
                </p>
              )}
              {reasonRequired && (
                <FormField label="Alasan selisih (wajib)" required>
                  <TextInput
                    label=""
                    value={reason}
                    onChange={(e) => setReason(e.target.value)}
                    placeholder="Jelaskan penyebab selisih"
                    required
                    aria-label="Alasan selisih"
                    maxLength={500}
                    data-testid="close-reason"
                  />
                </FormField>
              )}
              {uncertain ? (
                <Button type="button" variant="primary" onClick={() => void load()}>Periksa Status Server</Button>
              ) : (
                <div className="flex gap-gutter-sm">
                  <Button type="submit" variant="primary" disabled={!previewUsable || previewLoading}>
                    Tutup Shift
                  </Button>
                  <Button type="button" variant="ghost" onClick={() => navigate('/dashboard')}>Batal</Button>
                </div>
              )}
              {!previewUsable && (
                <p className="font-body text-body-sm text-on-surface-variant">Tombol tutup shift aktif setelah pratinjau terbaru tersedia.</p>
              )}
            </form>
          </>
        )}

        {result && (
          <Button variant="secondary" onClick={() => navigate('/dashboard')}>Kembali ke Dashboard</Button>
        )}
      </main>

      <ConfirmationDialog
        data-testid="confirm-close-dialog"
        isOpen={confirmOpen}
        onConfirm={() => void handleConfirmClose()}
        onCancel={() => setConfirmOpen(false)}
        title="Konfirmasi Tutup Shift"
        message={confirmMessage}
        confirmLabel="Confirm"
        cancelLabel="Cancel"
        confirmVariant="danger"
        pending={submitting}
      />
    </div>
  )
}
