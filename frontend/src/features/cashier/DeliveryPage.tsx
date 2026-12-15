// F3-B: Terima kiriman stok + riwayat mutasi (AUD-07/AUD-09/AUD-10).
import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate, useOutletContext } from 'react-router-dom'
import {
  receiveDelivery,
  allocateDeliveryReference,
  listStockMovements,
  getDeliveryStatus,
  type DeliveryRequest,
  type DeliveryResponse,
  type DeliveryStatusState,
  type StockMovementItem,
} from '@/features/f3/api'
import { fetchShiftState, type ShiftStateKind } from '@/features/f3/activeShift'
import { Button, FormField, IntegerInput, TextInput, Alert, LoadingSkeleton, StatusBadge, EmptyState } from '@/components/ui'
import { Header } from '@/components/layout/Header'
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
import { stockMovementLabel, stockMovementVariant } from '@/features/f3/stockMovement'
import {
  clearDeliveryAllocationDraft,
  ensureDeliveryAllocationDraft,
  saveDeliveryAllocationRef,
} from '@/features/f3/deliveryReference'

export function DeliveryPage() {
  const navigate = useNavigate()
  const context = useOutletContext<{ toggleDrawer: () => void }>()
  const toggleDrawer = context?.toggleDrawer ?? (() => {})
  const [kind, setKind] = useState<ShiftStateKind | 'loading'>('loading')
  const [shiftId, setShiftId] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [qty, setQty] = useState<number | null>(0)
  const [ref, setRef] = useState('')
  const [operationId, setOperationId] = useState<string | null>(null)
  const [refLoading, setRefLoading] = useState(false)
  const [refError, setRefError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [pending, setPending] = useState<PendingMutation<DeliveryRequest> | null>(null)
  const [checkingStatus, setCheckingStatus] = useState(false)
  const [statusText, setStatusText] = useState<string | null>(null)
  const [statusFailed, setStatusFailed] = useState(false)
  const [statusState, setStatusState] = useState<DeliveryStatusState | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [result, setResult] = useState<DeliveryResponse | null>(null)
  const [movements, setMovements] = useState<StockMovementItem[]>([])
  const locked = pending !== null

  const allocationFlight = useRef<{ key: string; promise: Promise<boolean> } | null>(null)
  const pageStateRef = useRef<{ kind: ShiftStateKind | 'loading'; shiftId: number | null; pending: PendingMutation<DeliveryRequest> | null }>({
    kind: 'loading', shiftId: null, pending: null,
  })
  pageStateRef.current = { kind, shiftId, pending }

  const ensureReference = useCallback(async (owner: string, activeShiftId: number): Promise<boolean> => {
    const draft = ensureDeliveryAllocationDraft(owner, activeShiftId)
    if (draft.storageFailed || !draft.operationId) {
      setOperationId(null)
      setRef('')
      setRefError('Penyimpanan identitas kiriman tidak tersedia, jadi nomor kiriman tidak dapat dibuat. Muat ulang tab lalu coba lagi.')
      return false
    }
    setOperationId(draft.operationId)
    const flightKey = `${owner}:${activeShiftId}:${draft.operationId}`
    if (allocationFlight.current?.key === flightKey) return allocationFlight.current.promise
    const promise = (async (): Promise<boolean> => {
      setRefLoading(true)
      setRefError(null)
      try {
        const res = await allocateDeliveryReference({ operation_id: draft.operationId as string, shift: activeShiftId })
        if (!res || res.ok !== true || res.operation_id !== draft.operationId
          || typeof res.ref !== 'string' || !/^KRM-\d{8}-\d{2,}$/.test(res.ref)
          || typeof res.business_date !== 'string' || !Number.isSafeInteger(res.seq) || res.seq < 1) {
          throw new Error('Respons nomor kiriman tidak lengkap dari server.')
        }
        setRef(res.ref)
        setOperationId(draft.operationId)
        saveDeliveryAllocationRef(owner, activeShiftId, draft.operationId, res.ref, res.business_date)
        if (res.refreshed) {
          setNotice(`Nomor kiriman diperbarui untuk tanggal bisnis baru: ${res.ref}. Alokasi lama yang belum diserahkan ditinggalkan.`)
        }
        return true
      } catch (e) {
        setRef('')
        setRefError(mutationErrorMessage(e, 'Nomor kiriman gagal dibuat. Kiriman diblokir sampai nomor tersedia.'))
        return false
      } finally {
        setRefLoading(false)
        if (allocationFlight.current?.key === flightKey) allocationFlight.current = null
      }
    })()
    allocationFlight.current = { key: flightKey, promise }
    return promise
  }, [])

  const load = useCallback(async () => {
    const owner = currentPendingOwner()
    const existing = owner ? readPendingMutation<DeliveryRequest>(owner, 'delivery') : null
    if (existing) {
      setPending(existing)
      setQty(existing.payload.qty)
      setRef(existing.payload.ref)
      setOperationId(existing.payload.operation_id ?? null)
    }
    setKind('loading')
    const state = await fetchShiftState()
    setKind(state.kind)
    const activeShiftId = state.kind === 'own' ? state.active?.id ?? null : null
    setShiftId(activeShiftId)
    if (!existing && state.kind === 'own' && activeShiftId !== null && owner) {
      await ensureReference(owner, activeShiftId)
    }
    // Mutasi stok/riwayat terbaca tidak membuka kunci tuple asli yang belum pasti.
    try {
      const res = await listStockMovements(20)
      setMovements(res?.stock_movement ?? [])
    } catch {
      setMovements([])
    }
  }, [ensureReference])

  useEffect(() => { void load() }, [load])

  // Draf yang belum diserahkan mengikuti tanggal bisnis server saat tab kembali
  // fokus; tuple yang sudah diserahkan (pending) tidak pernah dialokasikan ulang.
  useEffect(() => {
    const onFocus = () => {
      const state = pageStateRef.current
      if (state.kind !== 'own' || state.shiftId === null || state.pending) return
      const owner = currentPendingOwner()
      if (owner) void ensureReference(owner, state.shiftId)
    }
    window.addEventListener('focus', onFocus)
    return () => window.removeEventListener('focus', onFocus)
  }, [ensureReference])

  const clearLockedMutation = () => {
    if (pending) clearPendingMutation(pending.owner, 'delivery')
    setPending(null)
    setStatusText(null); setStatusFailed(false); setStatusState(null)
  }

  const checkStatus = async () => {
    if (!pending || checkingStatus) return
    setCheckingStatus(true)
    setStatusText(null); setStatusFailed(false); setStatusState(null)
    try {
      const expected = pending.payload
      const res = await getDeliveryStatus({ shift: expected.shift, ref: expected.ref, qty: expected.qty })
      if (!res || res.ok !== true || res.shift !== expected.shift || res.ref !== expected.ref || res.qty !== expected.qty
        || (res.state !== 'recorded' && res.state !== 'not_recorded' && res.state !== 'conflict')) {
        throw new Error('Respons status kiriman tidak lengkap atau tuple tidak cocok.')
      }
      setStatusState(res.state)
      if (res.state === 'recorded') {
        setStatusText('Status kiriman: Kiriman asli tercatat di server untuk tuple persis ini.')
      } else if (res.state === 'not_recorded') {
        setStatusText('Status kiriman: Belum tercatat menurut status server untuk tuple ini. Ini bukan izin mengirim ulang; kunci tetap aktif.')
      } else {
        setStatusText('Status kiriman: Konflik pada tuple asli. Kunci tetap aktif; periksa data kiriman sebelum tindakan manual di luar halaman ini.')
      }
    } catch {
      setStatusFailed(true)
      setStatusText('Pemeriksaan status kiriman gagal atau responsnya tidak lengkap. Kunci tetap aktif.')
    } finally {
      setCheckingStatus(false)
    }
  }

  const completeRecorded = () => {
    if (!pending || checkingStatus || statusFailed || statusState !== 'recorded' || currentPendingOwner() !== pending.owner) return
    clearDeliveryAllocationDraft(pending.owner, pending.payload.shift)
    setOperationId(null)
    setRefError(null)
    clearLockedMutation()
    setQty(0)
    setRef('')
    setNotice('Kiriman asli terkonfirmasi tercatat. Formulir kosong aktif kembali untuk shift saat ini.')
    void load()
  }

  const resubmitRecordedTuple = async () => {
    if (!pending || checkingStatus || statusFailed || statusState !== 'not_recorded') return
    if (currentPendingOwner() !== pending.owner) {
      setStatusText('Sesi pemilik operasi asli sudah berubah. Kunci tetap aktif.')
      return
    }
    setCheckingStatus(true)
    setError(null)
    try {
      const state = await fetchShiftState()
      if (state.kind !== 'own' || !state.active || state.active.id !== pending.payload.shift) {
        setStatusState(null)
        setStatusText('Shift asli tidak lagi menjadi shift aktif milik Anda, jadi tuple lama tidak dikirim ulang. Kunci tetap aktif; periksa status lagi.')
        return
      }
      const res = await receiveDelivery(pending.payload)
      if (!res) {
        clearLockedMutation()
        setError('Sesi tidak berlaku. Silakan masuk kembali.')
        return
      }
      if (!isSafeIntegerValue(res.stock) || res.stock < 0 || ('duplicate' in res && res.duplicate !== undefined && typeof res.duplicate !== 'boolean')) {
        throw new Error('Respons server tidak lengkap untuk pengiriman ulang kiriman.')
      }
      clearDeliveryAllocationDraft(pending.owner, pending.payload.shift)
      setOperationId(null)
      setRefError(null)
      clearLockedMutation()
      setQty(0)
      setRef('')
      setNotice('Tuple kiriman asli terkirim ulang tepat satu kali dan tercatat di server. Formulir kosong aktif kembali.')
      void load()
    } catch (e) {
      if (classifyMutationOutcome(e) === 'definitive') {
        clearLockedMutation()
        setError(mutationErrorMessage(e, 'Pengiriman ulang kiriman ditolak server.'))
        void load()
      } else {
        setStatusState(null)
        setStatusFailed(true)
        setStatusText('Pengiriman ulang kiriman belum memiliki hasil pasti. Kunci tetap aktif; periksa status tuple asli lagi sebelum tindakan lain.')
      }
    } finally {
      setCheckingStatus(false)
    }
  }

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (locked || submitting) return
    if (kind !== 'own' || shiftId === null || qty === null) {
      setError('Tidak ada shift aktif milik Anda.')
      return
    }
    const owner = currentPendingOwner()
    if (!owner) { setError('Sesi tidak berlaku. Silakan masuk kembali.'); return }
    if (refLoading || refError || !ref.trim() || !operationId) {
      setError('Nomor kiriman belum tersedia. Kiriman diblokir sampai nomor otomatis dibuat server.')
      return
    }
    const payload: DeliveryRequest = { shift: shiftId, qty, ref: ref.trim(), operation_id: operationId }
    const record = writePendingMutation(owner, { kind: 'delivery', owner, payload: freezeExactPayload(payload) })
    if (record.storageFailed) { setError('Penyimpanan pengaman hasil tidak tersedia, jadi kiriman tidak dikirim. Muat ulang tab lalu coba lagi.'); return }
    setPending(record)
    setStatusText(null); setStatusFailed(false); setStatusState(null)
    setSubmitting(true)
    setError(null); setNotice(null)
    try {
      const res = await receiveDelivery(record.payload)
      if (!res) {
        clearPendingMutation(owner, 'delivery'); setPending(null)
        setError('Sesi tidak berlaku. Silakan masuk kembali.')
        return
      }
      if (!isSafeIntegerValue(res.stock) || res.stock < 0 || ('duplicate' in res && res.duplicate !== undefined && typeof res.duplicate !== 'boolean')) {
        throw new Error('Respons server tidak lengkap untuk penerimaan kiriman.')
      }
      clearPendingMutation(owner, 'delivery'); setPending(null)
      clearDeliveryAllocationDraft(owner, shiftId)
      setOperationId(null)
      setRefError(null)
      setResult(res)
      setQty(0)
      setRef('')
      await load()
    } catch (e) {
      if (classifyMutationOutcome(e) === 'definitive') {
        clearPendingMutation(owner, 'delivery'); setPending(null)
        setError(mutationErrorMessage(e, 'Gagal menerima kiriman.'))
      } else {
        setError('Tuple kiriman ini belum memiliki hasil pasti. Tuple asli tetap terkunci sampai status tuple persis tercatat.')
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
        {notice && <Alert title="Status kiriman selesai" variant="success" message={notice} dismissible onDismiss={() => setNotice(null)} />}
        {pending && (
          <section aria-label="Hasil kiriman belum pasti" className="flex flex-col gap-gutter-sm rounded border border-error bg-error-container p-gutter-md text-on-error-container">
            <h2 className="font-title text-title-md">Hasil kiriman belum pasti</h2>
            <p className="font-body text-body-sm">Shift #{pending.payload.shift} · ref {pending.payload.ref} · qty {pending.payload.qty} pcs</p>
            <p className="font-body text-body-sm">Nomor referensi, jumlah, dan shift asli dikunci. Status hanya boleh menyelesaikan tuple persis ini.</p>
            <div>
              <Button type="button" variant="primary" onClick={() => void checkStatus()} loading={checkingStatus} disabled={checkingStatus}>Periksa status kiriman asli</Button>
            </div>
            {statusText && <p role="status" className={statusFailed ? 'font-body text-body-sm font-semibold' : 'font-body text-body-sm'}>{statusText}</p>}
            {statusState === 'recorded' && (
              <div>
                <Button type="button" variant="secondary" onClick={completeRecorded}>Selesai — kiriman asli tercatat</Button>
              </div>
            )}
            {statusState === 'not_recorded' && (
              <div className="flex flex-col gap-gutter-xs">
                <p className="font-body text-body-sm">Status server menyatakan tuple ini belum tercatat. Satu-satunya pengiriman ulang yang diizinkan adalah tuple asli yang sama pada shift asli yang sama.</p>
                <div>
                  <Button type="button" variant="secondary" onClick={() => void resubmitRecordedTuple()} loading={checkingStatus} disabled={checkingStatus}>Kirim ulang tuple asli yang sama</Button>
                </div>
              </div>
            )}
          </section>
        )}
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
            {refError && !error && <Alert title="Nomor kiriman gagal dibuat" variant="error" message={refError} />}
            <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-md">
              <fieldset disabled={locked || submitting} className="contents">
              <FormField label="Nomor kiriman">
                <TextInput
                  label=""
                  value={ref}
                  readOnly
                  placeholder={refLoading ? 'Memuat nomor kiriman…' : 'Nomor kiriman tidak tersedia'}
                  aria-label="Nomor kiriman"
                  data-testid="delivery-ref"
                />
                <p className="font-body text-body-sm text-on-surface-variant">Nomor kiriman dibuat otomatis oleh sistem.</p>
                {refLoading && <p role="status" className="font-body text-body-sm text-on-surface-variant">Memuat nomor kiriman…</p>}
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
                <Button type="submit" variant="primary" loading={submitting} disabled={submitting || locked || refLoading || !!refError || !ref || !operationId}>Terima Kiriman</Button>
                <Button type="button" variant="ghost" onClick={() => navigate('/dashboard')}>Batal</Button>
              </div>
              </fieldset>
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
                    {stockMovementLabel(m.type)} · {m.quantity} pcs · {m.actor}
                    {m.reference_id ? ` · ref ${m.reference_id}` : ''}
                  </span>
                  <StatusBadge variant={stockMovementVariant(m.type)}>{m.reason ?? stockMovementLabel(m.type)}</StatusBadge>
                </li>
              ))}
            </ul>
          )}
        </section>
      </main>
    </div>
  )
}
