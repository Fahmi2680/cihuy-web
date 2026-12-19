// F3-B: Pratinjau & tutup shift + rekam selisih (AUD-01/AUD-02/AUD-09/AUD-10).
import { useCallback, useEffect, useMemo, useState } from 'react'
import { useNavigate, useOutletContext } from 'react-router-dom'
import {
  previewClose,
  closeShift,
  type PreviewCloseResponse,
  type CloseRequest,
  type CloseResponse,
} from '@/features/f3/api'
import { fetchShiftState, type ShiftStateKind } from '@/features/f3/activeShift'
import { Button, FormField, IntegerInput, CurrencyInput, TextInput, Alert, LoadingSkeleton, SummaryCard, ConfirmationDialog } from '@/components/ui'
import { Header } from '@/components/layout/Header'
import { formatCurrency } from '@/types/index'
import {
  classifyMutationOutcome,
  clearPendingMutation,
  currentPendingOwner,
  freezeExactPayload,
  isSafeIntegerValue,
  mutationErrorMessage,
  readPendingMutation,
  writePendingMutation,
  type PendingMutation,
} from '@/features/f3/pendingMutation'
import { PendingMutationPanel, type ManualOutcome } from '@/features/f3/PendingMutationPanel'

interface ClosePendingPayload extends CloseRequest {
  preview: PreviewCloseResponse
}

const UNKNOWN_REASON = 'Penyebab belum diketahui; perlu pemeriksaan Owner'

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
  const [otherPhysical, setOtherPhysical] = useState<Record<number, number | null>>({})
  const [expenses, setExpenses] = useState<number | null>(0)
  const [deposit, setDeposit] = useState<number | null>(0)
  const [reason, setReason] = useState('')
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [pending, setPending] = useState<PendingMutation<ClosePendingPayload> | null>(null)
  const [checkingEvidence, setCheckingEvidence] = useState(false)
  const [evidenceText, setEvidenceText] = useState<string | null>(null)
  const [evidenceFailed, setEvidenceFailed] = useState(false)
  const [manualOutcome, setManualOutcome] = useState<ManualOutcome | null>(null)
  const [evidenceOutcome, setEvidenceOutcome] = useState<ManualOutcome | null>(null)
  const [attested, setAttested] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  const [result, setResult] = useState<CloseResponse | null>(null)
  const locked = pending !== null

  const applyPendingFields = useCallback((payload: ClosePendingPayload) => {
    setShiftId(payload.shift)
    setPhysical(payload.physical)
    const nextOther: Record<number, number | null> = {}
    for (const item of payload.inventory_counts ?? []) {
      if (item.catalog_id !== 5) nextOther[item.catalog_id] = item.physical_quantity
    }
    setOtherPhysical(nextOther)
    setExpenses(payload.expenses)
    setDeposit(payload.deposit)
    setReason(payload.reason ?? '')
    setPreview(payload.preview)
    setPreviewStale(false)
  }, [])

  const loadPreview = useCallback(async (id: number, exp: number | null) => {
    if (locked) return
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
  }, [locked])

  const load = useCallback(async () => {
    const owner = currentPendingOwner()
    const existing = owner ? readPendingMutation<ClosePendingPayload>(owner, 'close-shift') : null
    if (existing) {
      setPending(existing)
      applyPendingFields(existing.payload)
    }
    setKind('loading')
    const state = await fetchShiftState()
    setKind(state.kind)
    if (existing) {
      // Snapshot dan payload asli dipertahankan; status baca tidak membuka kunci.
      return
    }
    if (state.kind === 'own' && state.active) {
      setShiftId(state.active.id)
      await loadPreview(state.active.id, expenses)
    } else {
      setShiftId(null)
      setPreview(null)
      setPreviewStale(true)
    }
    // expenses adalah snapshot awal pratinjau; perubahan setelahnya menandai stale.
  }, [applyPendingFields, loadPreview])

  useEffect(() => { void load() }, [load])

  const clearLockedMutation = () => {
    if (pending) clearPendingMutation(pending.owner, 'close-shift')
    setPending(null)
    setConfirmOpen(false)
    setEvidenceText(null); setEvidenceFailed(false); setManualOutcome(null); setEvidenceOutcome(null); setAttested(false)
  }

  const checkEvidence = async () => {
    if (!pending || checkingEvidence) return
    setCheckingEvidence(true)
    setEvidenceText(null); setEvidenceFailed(false); setManualOutcome(null); setEvidenceOutcome(null); setAttested(false)
    try {
      const state = await fetchShiftState()
      if (state.kind === 'unavailable') throw new Error('Status shift tidak tersedia.')
      if (state.kind === 'own' && state.active) {
        const sameShift = state.active.id === pending.payload.shift
        setEvidenceOutcome(sameShift ? 'not_recorded' : null)
        setEvidenceText(sameShift
          ? `Bukti penutupan: Shift #${state.active.id} masih aktif milik Anda.`
          : `Bukti penutupan tidak cocok: shift aktif Anda saat ini #${state.active.id}, bukan shift asli #${pending.payload.shift}.`)
      } else if (state.kind === 'none') {
        setEvidenceOutcome('recorded')
        setEvidenceText('Bukti penutupan: Tidak ada shift aktif. Periksa apakah shift asli sudah tertutup.')
      } else {
        setEvidenceText('Bukti penutupan tidak dapat disimpulkan karena shift aktif milik operator lain.')
      }
    } catch {
      setEvidenceFailed(true)
      setEvidenceText('Pemeriksaan bukti gagal atau responsnya tidak lengkap. Kunci tetap aktif; periksa kembali.')
    } finally {
      setCheckingEvidence(false)
    }
  }

  const completeManualReconciliation = () => {
    if (!pending || checkingEvidence || evidenceFailed || !evidenceText || evidenceOutcome === null || manualOutcome === null || manualOutcome !== evidenceOutcome || !attested) return
    clearLockedMutation()
    setPhysical(0); setOtherPhysical({}); setExpenses(0); setDeposit(0); setReason('')
    setPreview(null); setPreviewStale(true)
    setNotice('Rekonsiliasi manual selesai. Formulir kosong aktif kembali; tidak ada pengiriman ulang operasi lama.')
    void load()
  }

  const expectedLive = useMemo(() => {
    if (!preview || expenses === null) return null
    return preview.float_cash + preview.cash_sales - expenses
  }, [preview, expenses])
  const inventoryRows = useMemo(() => {
    if (!preview) return []
    if (preview.inventory && preview.inventory.length > 0) return preview.inventory
    return [{
      catalog_id: 5,
      name: 'Stok Gabungan Dimsum',
      unit: 'pcs',
      system_quantity: preview.stock,
      book_stock: preview.stock,
      pending_delta: 0,
      projected_physical: preview.stock,
      safe_available: preview.stock,
    }]
  }, [preview])
  const physicalFor = useCallback(
    (cid: number) => (cid === 5 ? physical ?? 0 : otherPhysical[cid] ?? 0),
    [physical, otherPhysical],
  )
  const inventoryDiffs = useMemo(
    () =>
      inventoryRows.map((row) => {
        const counted = physicalFor(row.catalog_id)
        return { ...row, physical_quantity: counted, difference: counted - row.system_quantity }
      }),
    [inventoryRows, physicalFor],
  )
  const anyInventoryDiff = inventoryDiffs.some((row) => row.difference !== 0)
  const physDiff = useMemo(() => {
    const row = inventoryDiffs.find((item) => item.catalog_id === 5)
    return row ? row.difference : null
  }, [inventoryDiffs])
  const cashDiff = useMemo(() => {
    if (expectedLive === null || deposit === null) return null
    return deposit - expectedLive
  }, [expectedLive, deposit])
  const reasonRequired = anyInventoryDiff || (cashDiff !== null && cashDiff !== 0)
  const previewUsable = preview !== null && !previewStale && expenses !== null && preview.expenses === expenses

  const handleExpensesChange = (value: number | null) => {
    if (locked) return
    setExpenses(value)
    setPreviewStale(true)
  }

  const handleRequestClose = (event: React.FormEvent) => {
    event.preventDefault()
    if (locked || submitting) return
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
    if (locked || submitting || shiftId === null || physical === null || expenses === null || deposit === null || !preview || expectedLive === null) return
    const owner = currentPendingOwner()
    if (!owner) { setConfirmOpen(false); setError('Sesi tidak berlaku. Silakan masuk kembali.'); return }
    const idempotencyKey = typeof crypto !== 'undefined' && 'randomUUID' in crypto
      ? crypto.randomUUID()
      : `close-${shiftId}-${physical}-${deposit}-${Date.now()}-${Math.random().toString(36).slice(2)}`
    const inventoryCounts = inventoryRows.map((row) => ({
      catalog_id: row.catalog_id,
      physical_quantity: physicalFor(row.catalog_id),
    }))
    const previewInventory = inventoryRows.map((row) => ({
      catalog_id: row.catalog_id,
      system_quantity: row.system_quantity,
    }))
    const payload: ClosePendingPayload = {
      shift: shiftId,
      physical,
      expenses,
      deposit,
      idempotency_key: idempotencyKey,
      reason: reason.trim() ? reason.trim() : undefined,
      preview_expected: expectedLive,
      preview_stock: preview.stock,
      inventory_counts: inventoryCounts,
      preview_inventory: previewInventory,
      preview: freezeExactPayload(preview),
    }
    const record = writePendingMutation(owner, { kind: 'close-shift', owner, payload: freezeExactPayload(payload) })
    if (record.storageFailed) { setConfirmOpen(false); setError('Penyimpanan pengaman hasil tidak tersedia, jadi penutupan shift tidak dikirim. Muat ulang tab lalu coba lagi.'); return }
    setPending(record)
    setEvidenceText(null); setEvidenceFailed(false); setManualOutcome(null); setEvidenceOutcome(null); setAttested(false)
    setSubmitting(true)
    setError(null); setNotice(null)
    try {
      const res = await closeShift({
        shift: record.payload.shift,
        physical: record.payload.physical,
        expenses: record.payload.expenses,
        deposit: record.payload.deposit,
        idempotency_key: record.payload.idempotency_key,
        reason: record.payload.reason,
        preview_expected: record.payload.preview_expected,
        preview_stock: record.payload.preview_stock,
        inventory_counts: record.payload.inventory_counts,
        preview_inventory: record.payload.preview_inventory,
      })
      setConfirmOpen(false)
      if (!res) {
        clearPendingMutation(owner, 'close-shift'); setPending(null)
        setError('Sesi tidak berlaku. Silakan masuk kembali.')
        return
      }
      if (!isSafeIntegerValue(res.expected) || !isSafeIntegerValue(res.cash_diff) || !isSafeIntegerValue(res.phys_diff)) {
        throw new Error('Respons server tidak lengkap untuk penutupan shift.')
      }
      clearPendingMutation(owner, 'close-shift'); setPending(null)
      setResult(res)
      await load()
    } catch (e) {
      setConfirmOpen(false)
      if (classifyMutationOutcome(e) === 'definitive') {
        clearPendingMutation(owner, 'close-shift'); setPending(null)
        setError(mutationErrorMessage(e, 'Gagal menutup shift.'))
      } else {
        setError('Penutupan shift ini belum memiliki hasil pasti. Payload dan pratinjau asli tetap terkunci sampai direkonsiliasi.')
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

  const resultInventoryDiffs = result?.inventory_diffs?.filter((item) => item.difference !== 0) ?? []
  const resultInventoryText = resultInventoryDiffs.length > 0
    ? ` Selisih stok: ${resultInventoryDiffs.map((item) => `${item.name} (#${item.catalog_id}) ${item.difference > 0 ? '+' : ''}${item.difference} ${item.unit}`).join('; ')}. Selisih stok dicatat sebagai discrepancy pending; stok sistem tidak diubah.`
    : result && result.phys_diff !== 0
      ? ` Selisih stok ID 5: ${result.phys_diff > 0 ? '+' : ''}${result.phys_diff} pcs. Selisih stok dicatat sebagai discrepancy pending; stok sistem tidak diubah.`
      : ' Selisih stok 0.'
  const confirmMessage = preview && expectedLive !== null
    ? `Kas pembuka ${formatCurrency(preview.float_cash)} + penjualan tunai ${formatCurrency(preview.cash_sales)} − pengeluaran ${formatCurrency(expenses ?? 0)} = expected ${formatCurrency(expectedLive)}. Setoran Anda ${formatCurrency(deposit ?? 0)} (selisih kas ${formatCurrency(cashDiff ?? 0)}). Stok sistem ${preview.stock} pcs, stok fisik ${physical ?? 0} pcs (selisih stok ${physDiff ?? 0}).${
        reasonRequired ? ` Alasan selisih: "${reason.trim()}". ${anyInventoryDiff ? 'Selisih stok dicatat sebagai discrepancy pending; stok sistem tidak diubah otomatis.' : 'Selisih kas dicatat pada audit penutupan shift.'}` : ''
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
            message={`Expected ${formatCurrency(result.expected)}, selisih kas ${formatCurrency(result.cash_diff)},${resultInventoryText}`}
            dismissible
            onDismiss={() => setResult(null)}
          />
        )}
        {error && <Alert title="Gagal menutup shift" variant="error" message={error} dismissible onDismiss={() => setError(null)} />}
        {notice && <Alert title="Rekonsiliasi selesai" variant="success" message={notice} dismissible onDismiss={() => setNotice(null)} />}
        {pending && (
          <PendingMutationPanel
            title="Hasil penutupan shift belum pasti"
            summary={`Shift #${pending.payload.shift} · fisik ${pending.payload.physical} pcs · pengeluaran ${formatCurrency(pending.payload.expenses)} · setoran ${formatCurrency(pending.payload.deposit)} · expected pratinjau ${formatCurrency(pending.payload.preview_expected)} · stok sistem pratinjau ${pending.payload.preview_stock} pcs.`}
            checkLabel="Periksa bukti penutupan"
            onCheck={() => void checkEvidence()}
            checking={checkingEvidence}
            evidenceText={evidenceText}
            evidenceFailed={evidenceFailed}
            outcome={manualOutcome}
            onOutcomeChange={setManualOutcome}
            attested={attested}
            onAttestedChange={setAttested}
            onComplete={completeManualReconciliation}
            completeDisabled={checkingEvidence}
            expectedOutcome={evidenceOutcome}
          />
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

        {(kind === 'own' || pending) && !result && (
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
                <Button type="button" variant="outline" onClick={() => shiftId !== null && void loadPreview(shiftId, expenses)} disabled={previewLoading || expenses === null || locked || submitting}>
                  Perbarui Pratinjau
                </Button>
              </section>
            )}
            <form onSubmit={handleRequestClose} className="flex flex-col gap-gutter-md">
              <fieldset disabled={locked || submitting} className="contents">
              {inventoryRows.map((row) => {
                const labelName = row.name ?? (row.catalog_id === 5 ? 'Stok Gabungan Dimsum' : `Produk #${row.catalog_id}`)
                return (
                  <FormField key={row.catalog_id} label={`Stok fisik ${labelName} (${row.unit})`} required>
                    {row.catalog_id === 5 ? (
                      <IntegerInput
                        label=""
                        value={physical}
                        onChange={setPhysical}
                        min={0}
                        placeholder="0"
                        required
                        aria-label={`Stok fisik ${labelName}`}
                        data-testid="close-physical"
                      />
                    ) : (
                      <IntegerInput
                        label=""
                        value={otherPhysical[row.catalog_id] ?? 0}
                        onChange={(value) => setOtherPhysical((prev) => ({ ...prev, [row.catalog_id]: value }))}
                        min={0}
                        placeholder="0"
                        required
                        aria-label={`Stok fisik ${labelName}`}
                        data-testid={`close-physical-${row.catalog_id}`}
                      />
                    )}
                  </FormField>
                )
              })}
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
              {preview && inventoryDiffs.length > 0 && (
                <div className="rounded border border-border-outline-variant bg-surface-low p-gutter-sm" data-testid="close-inventory-diffs">
                  <p className="font-label text-label-md text-on-surface">Selisih per stock holder</p>
                  <ul className="mt-gutter-xs flex flex-col gap-gutter-xs font-body text-body-sm text-on-surface-variant">
                    {inventoryDiffs.map((row) => {
                      const labelName = row.name ?? `Produk #${row.catalog_id}`
                      const state = row.difference === 0 ? 'sesuai' : row.difference > 0 ? 'lebih' : 'kurang'
                      return (
                        <li key={row.catalog_id} data-testid={`close-inventory-diff-${row.catalog_id}`}>
                          <span className="font-medium text-on-surface">{labelName}</span> <span>(#{row.catalog_id})</span>: sistem {row.system_quantity} {row.unit} · fisik {row.physical_quantity} {row.unit} ·{' '}
                          <strong className={row.difference === 0 ? 'text-on-surface' : 'text-error'}>
                            selisih {row.difference > 0 ? '+' : ''}{row.difference} {row.unit} ({state})
                          </strong>
                        </li>
                      )
                    })}
                  </ul>
                </div>
              )}
              {reasonRequired && (
                <>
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
                  <div className="-mt-gutter-sm">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setReason(UNKNOWN_REASON)}
                      data-testid="close-reason-unknown"
                    >
                      Penyebab belum diketahui — perlu pemeriksaan Owner
                    </Button>
                  </div>
                </>
              )}
              <div className="flex gap-gutter-sm">
                <Button type="submit" variant="primary" disabled={!previewUsable || previewLoading || locked || submitting}>
                  Tutup Shift
                </Button>
                <Button type="button" variant="ghost" onClick={() => navigate('/dashboard')}>Batal</Button>
              </div>
              {!previewUsable && !locked && (
                <p className="font-body text-body-sm text-on-surface-variant">Tombol tutup shift aktif setelah pratinjau terbaru tersedia.</p>
              )}
              </fieldset>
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
        onCancel={() => { if (!locked && !submitting) setConfirmOpen(false) }}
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
