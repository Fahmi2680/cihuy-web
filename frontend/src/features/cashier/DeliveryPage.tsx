// F3-B + F3-EXT: Terima kiriman stok multi-item + riwayat mutasi (AUD-07/AUD-09/AUD-10).
import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate, useOutletContext } from 'react-router-dom'
import {
  receiveDelivery,
  allocateDeliveryReference,
  listStockMovements,
  listKrmItems,
  getDeliveryStatus,
  getLegacyDeliveryStatus,
  deliveryFingerprint,
  type DeliveryRequest,
  type LegacyDeliveryRequest,
  type DeliveryResponse,
  type DeliveryStatusState,
  type DeliveryItemInput,
  type KrmItem,
  type StockMovementItem,
} from '@/features/f3/api'
import { isApiError } from '@/api/client'
import { fetchShiftState, type ShiftStateKind } from '@/features/f3/activeShift'
import { Button, FormField, IntegerInput, TextInput, Alert, LoadingSkeleton, StatusBadge, EmptyState } from '@/components/ui'
import { Header } from '@/components/layout/Header'
import {
  classifyDeliveryMutationOutcome,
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
import { stockMovementLabel, stockMovementVariant } from '@/features/f3/stockMovement'
import {
  clearDeliveryAllocationDraft,
  ensureDeliveryAllocationDraft,
  saveDeliveryAllocationRef,
} from '@/features/f3/deliveryReference'

interface ItemRow { key: number; catalog_id: number | null; quantity: number | null }
type DeliveryPayload = DeliveryRequest | LegacyDeliveryRequest

function isLegacyPayload(p: Readonly<DeliveryPayload>): p is Readonly<LegacyDeliveryRequest> {
  return 'qty' in p && !('items' in p)
}

function sortedItems(items: DeliveryItemInput[]): DeliveryItemInput[] {
  return [...items]
    .sort((a, b) => a.catalog_id - b.catalog_id)
    .map((i) => ({ catalog_id: i.catalog_id, quantity: i.quantity }))
}

function sameItems(a: DeliveryItemInput[], b: DeliveryItemInput[]): boolean {
  const sa = sortedItems(a)
  const sb = sortedItems(b)
  return sa.length === sb.length && sa.every((item, idx) => item.catalog_id === sb[idx].catalog_id && item.quantity === sb[idx].quantity)
}

function validReceiveResponse(res: DeliveryResponse | null): boolean {
  return !!res && res.ok === true && isSafeIntegerValue(res.stock) && res.stock >= 0
    && ('duplicate' in res && res.duplicate !== undefined ? typeof res.duplicate === 'boolean' : true)
    && (!res.items || (Array.isArray(res.items) && res.items.every(
      (i) => isSafeIntegerValue(i.catalog_id) && isSafeIntegerValue(i.quantity)
        && isSafeIntegerValue(i.system_quantity) && i.system_quantity >= 0,
    )))
}

export function DeliveryPage() {
  const navigate = useNavigate()
  const context = useOutletContext<{ toggleDrawer: () => void }>()
  const toggleDrawer = context?.toggleDrawer ?? (() => {})
  const [kind, setKind] = useState<ShiftStateKind | 'loading'>('loading')
  const [shiftId, setShiftId] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [rows, setRows] = useState<ItemRow[]>([{ key: 0, catalog_id: null, quantity: null }])
  const [source, setSource] = useState('')
  const [note, setNote] = useState('')
  const [pickerItems, setPickerItems] = useState<KrmItem[]>([])
  const [pickerError, setPickerError] = useState<string | null>(null)
  const [ref, setRef] = useState('')
  const [operationId, setOperationId] = useState<string | null>(null)
  const [refLoading, setRefLoading] = useState(false)
  const [refError, setRefError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [pending, setPending] = useState<PendingMutation<DeliveryPayload> | null>(null)
  const [checkingStatus, setCheckingStatus] = useState(false)
  const [statusText, setStatusText] = useState<string | null>(null)
  const [statusFailed, setStatusFailed] = useState(false)
  const [statusState, setStatusState] = useState<DeliveryStatusState | null>(null)
  const [panelOutcome, setPanelOutcome] = useState<ManualOutcome | null>(null)
  const [attested, setAttested] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  const [result, setResult] = useState<DeliveryResponse | null>(null)
  const [movements, setMovements] = useState<StockMovementItem[]>([])
  const locked = pending !== null
  const rowKeyRef = useRef(1)

  useEffect(() => {
    setPanelOutcome(null)
    setAttested(false)
  }, [pending?.payload.ref, pending?.payload.operation_id, statusState])

  const expectedOutcome = statusState === 'recorded' || statusState === 'not_recorded' ? statusState : null
  const showPanelOptions = expectedOutcome !== null
  const panelCompleteDisabled = checkingStatus
    || statusFailed
    || expectedOutcome === null
    || currentPendingOwner() !== pending?.owner

  const escalationNote = pending && (statusState === 'conflict' || statusState === 'unverifiable')
    ? [
        'Eskalasi ke Owner dengan detail operasi asli ini. Jangan kirim ulang atau hapus pending sendiri.',
        `Shift: #${pending.payload.shift}`,
        `Ref: ${pending.payload.ref}`,
        `Operation ID: ${pending.payload.operation_id ?? '(historis null)'}`,
        `Payload: ${isLegacyPayload(pending.payload) ? `qty ${pending.payload.qty} (format lama)` : pending.payload.items.map((i) => `#${i.catalog_id}×${i.quantity}`).join(', ')}`,
        `Status: ${statusState ?? 'belum diperiksa'}`,
        'Kirim detail ini ke Owner untuk pemeriksaan manual; backend tidak memiliki resolusi otomatis.',
      ].join('\n')
    : null

  const allocationFlight = useRef<{ key: string; promise: Promise<boolean> } | null>(null)
  const pageStateRef = useRef<{ kind: ShiftStateKind | 'loading'; shiftId: number | null; pending: PendingMutation<DeliveryPayload> | null }>({
    kind: 'loading', shiftId: null, pending: null,
  })
  pageStateRef.current = { kind, shiftId, pending }

  const resetForm = useCallback(() => {
    setRows([{ key: rowKeyRef.current++, catalog_id: null, quantity: null }])
    setSource('')
    setNote('')
  }, [])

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
    const existing = owner ? readPendingMutation<DeliveryPayload>(owner, 'delivery') : null
    if (existing) {
      setPending(existing)
      const p = existing.payload
      setRef(p.ref)
      setOperationId(p.operation_id ?? null)
      if (isLegacyPayload(p)) {
        setRows([{ key: rowKeyRef.current++, catalog_id: 5, quantity: p.qty }])
      } else {
        setRows(p.items.map((i) => ({ key: rowKeyRef.current++, catalog_id: i.catalog_id, quantity: i.quantity })))
        setSource(p.source ?? '')
        setNote(p.note ?? '')
      }
    }
    setKind('loading')
    const state = await fetchShiftState()
    setKind(state.kind)
    const activeShiftId = state.kind === 'own' ? state.active?.id ?? null : null
    setShiftId(activeShiftId)
    if (!existing && state.kind === 'own' && activeShiftId !== null && owner) {
      await ensureReference(owner, activeShiftId)
    }
    try {
      const res = await listKrmItems()
      if (!res || res.ok !== true || !Array.isArray(res.catalog)) throw new Error('Respons daftar produk kiriman tidak lengkap.')
      setPickerItems(res.catalog)
      setPickerError(null)
    } catch {
      setPickerItems([])
      setPickerError('Daftar produk yang dapat diterima tidak dapat dimuat. Kiriman diblokir sampai daftar tersedia.')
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
      if (isLegacyPayload(expected)) {
        const res = await getLegacyDeliveryStatus({ shift: expected.shift, ref: expected.ref, qty: expected.qty })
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
        return
      }
      const res = await getDeliveryStatus({ shift: expected.shift, ref: expected.ref, operation_id: expected.operation_id })
      if (!res || res.ok !== true || res.action !== 'status' || res.ref !== expected.ref
        || (res.state !== 'recorded' && res.state !== 'not_recorded' && res.state !== 'unverifiable' && res.state !== 'conflict')
        || !(res.fingerprint === null || typeof res.fingerprint === 'string')
        || !Array.isArray(res.items)
        || !res.items.every((i) => isSafeIntegerValue(i.catalog_id) && isSafeIntegerValue(i.quantity))) {
        throw new Error('Respons status kiriman tidak lengkap atau tuple tidak cocok.')
      }
      if (res.state === 'recorded') {
        const expectedFingerprint = await deliveryFingerprint({
          branch_id: 'PLAJU',
          duty_id: expected.shift,
          receiver: pending.owner,
          ref: expected.ref,
          source: expected.source,
          note: expected.note,
          items: expected.items,
        })
        const match = sameItems(res.items, expected.items)
          && (res.fingerprint === null || res.fingerprint === expectedFingerprint)
        if (match) {
          setStatusState('recorded')
          setStatusText('Status kiriman: Kiriman asli tercatat di server dan cocok persis dengan payload yang dikunci.')
        } else {
          setStatusState('conflict')
          setStatusText('Status kiriman tercatat tetapi tidak cocok dengan payload asli. Kunci tetap aktif; periksa data kiriman sebelum tindakan manual di luar halaman ini.')
        }
      } else if (res.state === 'not_recorded') {
        setStatusState('not_recorded')
        setStatusText('Status kiriman: Belum tercatat menurut status server untuk tuple ini. Ini bukan izin mengirim ulang; kunci tetap aktif.')
      } else if (res.state === 'unverifiable') {
        setStatusState('unverifiable')
        setStatusText('Status kiriman: Korelasi kiriman asli tidak dapat dibuktikan server. Kunci tetap aktif; verifikasi manual diperlukan sebelum tindakan apa pun.')
      } else {
        setStatusState('conflict')
        setStatusText('Status kiriman: Konflik pada tuple asli. Kunci tetap aktif; periksa data kiriman sebelum tindakan manual di luar halaman ini.')
      }
    } catch (e) {
      if (isApiError(e) && e.status === 409) {
        setStatusState('conflict')
        setStatusText('Status kiriman: Konflik pada tuple asli. Kunci tetap aktif; periksa data kiriman sebelum tindakan manual di luar halaman ini.')
      } else {
        setStatusFailed(true)
        setStatusText('Pemeriksaan status kiriman gagal atau responsnya tidak lengkap. Kunci tetap aktif.')
      }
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
    resetForm()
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
      // Pending legacy {qty} dikirim ulang dengan pemetaan kompatibilitas
      // items [{catalog_id: 5, quantity: qty}] pada operation/ref/shift asli.
      const sendPayload: DeliveryRequest = isLegacyPayload(pending.payload)
        ? {
          shift: pending.payload.shift,
          ref: pending.payload.ref,
          operation_id: pending.payload.operation_id ?? '',
          items: [{ catalog_id: 5, quantity: pending.payload.qty }],
        }
        : pending.payload
      if (!sendPayload.operation_id) {
        setStatusText('Identitas operasi asli tidak tersedia, jadi tuple lama tidak dapat dikirim ulang. Kunci tetap aktif.')
        return
      }
      const res = await receiveDelivery(sendPayload)
      if (!res) {
        setStatusState(null)
        setStatusFailed(true)
        setStatusText('Sesi tidak berlaku. Pending asli tetap terkunci; masuk kembali lalu periksa status tuple ini.')
        return
      }
      if (!validReceiveResponse(res)) {
        throw new Error('Respons server tidak lengkap untuk pengiriman ulang kiriman.')
      }
      clearDeliveryAllocationDraft(pending.owner, pending.payload.shift)
      setOperationId(null)
      setRefError(null)
      clearLockedMutation()
      resetForm()
      setRef('')
      setNotice('Tuple kiriman asli terkirim ulang tepat satu kali dan tercatat di server. Formulir kosong aktif kembali.')
      void load()
    } catch (e) {
      const outcome = classifyDeliveryMutationOutcome(e)
      if (outcome === 'definitive') {
        clearLockedMutation()
        setError(mutationErrorMessage(e, 'Pengiriman ulang kiriman ditolak server.'))
        void load()
      } else if (outcome === 'conflict') {
        setStatusState('conflict')
        setStatusText('Konflik server saat mengirim ulang tuple asli. Pending tetap terkunci; periksa status operasi sebelum tindakan apa pun.')
      } else {
        setStatusState(null)
        setStatusFailed(true)
        setStatusText('Pengiriman ulang kiriman belum memiliki hasil pasti. Kunci tetap aktif; periksa status tuple asli lagi sebelum tindakan lain.')
      }
    } finally {
      setCheckingStatus(false)
    }
  }

  const mergedItems = (): DeliveryItemInput[] | null => {
    const merged = new Map<number, number>()
    for (const row of rows) {
      if (row.catalog_id === null || row.quantity === null
        || !isSafeIntegerValue(row.catalog_id) || !isSafeIntegerValue(row.quantity)
        || row.quantity < 1 || row.quantity > 1000000) {
        return null
      }
      merged.set(row.catalog_id, (merged.get(row.catalog_id) ?? 0) + row.quantity)
    }
    const items = [...merged.entries()].map(([catalog_id, quantity]) => ({ catalog_id, quantity }))
    if (items.length === 0 || items.some((i) => i.quantity > 1000000)) return null
    return sortedItems(items)
  }

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (locked || submitting) return
    if (kind !== 'own' || shiftId === null) {
      setError('Tidak ada shift aktif milik Anda.')
      return
    }
    const owner = currentPendingOwner()
    if (!owner) { setError('Sesi tidak berlaku. Silakan masuk kembali.'); return }
    if (refLoading || refError || !ref.trim() || !operationId) {
      setError('Nomor kiriman belum tersedia. Kiriman diblokir sampai nomor otomatis dibuat server.')
      return
    }
    const items = mergedItems()
    if (!items) {
      setError('Lengkapi produk dan jumlah yang benar (1–1000000) untuk setiap baris kiriman.')
      return
    }
    const payload: DeliveryRequest = { shift: shiftId, ref: ref.trim(), operation_id: operationId, items }
    const trimmedSource = source.trim()
    if (trimmedSource) payload.source = trimmedSource
    const trimmedNote = note.trim()
    if (trimmedNote) payload.note = trimmedNote
    const record = writePendingMutation(owner, { kind: 'delivery', owner, payload: freezeExactPayload(payload) })
    if (record.storageFailed) { setError('Penyimpanan pengaman hasil tidak tersedia, jadi kiriman tidak dikirim. Muat ulang tab lalu coba lagi.'); return }
    setPending(record)
    setStatusText(null); setStatusFailed(false); setStatusState(null)
    setSubmitting(true)
    setError(null); setNotice(null)
    try {
      const res = await receiveDelivery(record.payload as DeliveryRequest)
      if (!res) {
        setStatusState(null)
        setStatusFailed(true)
        setStatusText('Sesi tidak berlaku. Pending asli tetap terkunci; masuk kembali lalu periksa status tuple ini.')
        return
      }
      if (!validReceiveResponse(res)) {
        throw new Error('Respons server tidak lengkap untuk penerimaan kiriman.')
      }
      clearPendingMutation(owner, 'delivery'); setPending(null)
      clearDeliveryAllocationDraft(owner, shiftId)
      setOperationId(null)
      setRefError(null)
      setResult(res)
      resetForm()
      setRef('')
      await load()
    } catch (e) {
      const outcome = classifyDeliveryMutationOutcome(e)
      if (outcome === 'definitive') {
        clearPendingMutation(owner, 'delivery'); setPending(null)
        setError(mutationErrorMessage(e, 'Gagal menerima kiriman.'))
      } else if (outcome === 'conflict') {
        setStatusState('conflict')
        setStatusText('Konflik server pada tuple ini. Pending asli tetap terkunci; periksa status operasi sebelum tindakan apa pun.')
      } else {
        setStatusState(null)
        setStatusFailed(true)
        setStatusText('Hasil pengiriman belum pasti. Pending asli tetap terkunci; periksa status operasi sebelum tindakan apa pun.')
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
          <>
            <PendingMutationPanel
              title="Hasil kiriman belum pasti"
              summary={`Shift #${pending.payload.shift} · ref ${pending.payload.ref} · ${isLegacyPayload(pending.payload) ? `qty ${pending.payload.qty} pcs (format lama)` : pending.payload.items.map((i) => `#${i.catalog_id}×${i.quantity}`).join(', ')}. Operasi asli, fingerprint dan payload dikunci; tidak ada kirim ulang otomatis.`}
              checkLabel="Periksa status kiriman asli"
              onCheck={() => void checkStatus()}
              checking={checkingStatus}
              evidenceText={statusText}
              evidenceFailed={statusFailed}
              outcome={panelOutcome}
              onOutcomeChange={setPanelOutcome}
              attested={attested}
              onAttestedChange={setAttested}
              onComplete={() => {
                if (statusState === 'recorded') completeRecorded()
                else if (statusState === 'not_recorded') void resubmitRecordedTuple()
              }}
              completeLabel={statusState === 'not_recorded' ? 'Selesai — kirim ulang tuple asli' : 'Selesai — kiriman asli tercatat'}
              completeDisabled={panelCompleteDisabled}
              expectedOutcome={expectedOutcome}
              showOutcomeOptions={showPanelOptions}
              note={escalationNote ?? 'Jangan kirim ulang atau hapus pending sampai status asli terverifikasi.'}
            />
            {escalationNote && (
              <Button type="button" variant="ghost" onClick={() => void navigator.clipboard?.writeText(escalationNote)}>
                Salin detail eskalasi
              </Button>
            )}
          </>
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
              <FormField label="Produk diterima" required>
                <div className="flex flex-col gap-gutter-xs">
                  {rows.map((row, idx) => (
                    <div key={row.key} className="flex gap-gutter-sm items-end">
                      <select
                        value={row.catalog_id ?? ''}
                        onChange={(e) => setRows((prev) => prev.map((r) => (r.key === row.key ? { ...r, catalog_id: e.target.value === '' ? null : Number(e.target.value) } : r)))}
                        className="input-field min-h-[44px] flex-1 min-w-0"
                        aria-label={`Produk baris ${idx + 1}`}
                        data-testid={`delivery-catalog-${idx}`}
                        disabled={locked || submitting}
                      >
                        <option value="">Pilih produk</option>
                        {pickerItems.map((p) => (
                          <option key={p.id} value={p.id}>{p.name} ({p.unit}){p.is_internal === 1 ? ' — internal' : ''}</option>
                        ))}
                      </select>
                      <IntegerInput
                        label=""
                        value={row.quantity}
                        onChange={(v) => setRows((prev) => prev.map((r) => (r.key === row.key ? { ...r, quantity: v } : r)))}
                        min={1}
                        placeholder="Jumlah"
                        required
                        aria-label={`Jumlah baris ${idx + 1}`}
                        data-testid={`delivery-qty-${idx}`}
                      />
                      <Button
                        type="button"
                        variant="ghost"
                        onClick={() => setRows((prev) => prev.filter((r) => r.key !== row.key))}
                        disabled={rows.length <= 1}
                      >
                        Hapus
                      </Button>
                    </div>
                  ))}
                  <div>
                    <Button
                      type="button"
                      variant="secondary"
                      onClick={() => setRows((prev) => [...prev, { key: rowKeyRef.current++, catalog_id: null, quantity: null }])}
                      disabled={pickerItems.length === 0}
                    >
                      Tambah baris produk
                    </Button>
                  </div>
                  {pickerError && <p role="alert" className="font-body text-body-sm text-on-error-container">{pickerError}</p>}
                </div>
              </FormField>
              <FormField label="Sumber kiriman (opsional)">
                <TextInput label="" value={source} onChange={(e) => setSource(e.target.value)} aria-label="Sumber kiriman" data-testid="delivery-source" />
              </FormField>
              <FormField label="Catatan (opsional)">
                <TextInput label="" value={note} onChange={(e) => setNote(e.target.value)} aria-label="Catatan kiriman" data-testid="delivery-note" />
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
