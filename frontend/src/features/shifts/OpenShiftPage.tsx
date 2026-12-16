// F3-A: Buka shift operasional (AUD-08/AUD-09/AUD-10).
import { useCallback, useEffect, useState } from 'react'
import { useNavigate, useOutletContext } from 'react-router-dom'
import { openShift, listKrmItems, type OpenShiftRequest, type OpenShiftResponse, type KrmItem } from '@/api/client'
import { fetchShiftState, type ShiftStateKind } from '@/features/f3/activeShift'
import { Button, FormField, IntegerInput, CurrencyInput, Alert, LoadingSkeleton } from '@/components/ui'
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

export function OpenShiftPage() {
  const navigate = useNavigate()
  const context = useOutletContext<{ toggleDrawer: () => void }>()
  const toggleDrawer = context?.toggleDrawer ?? (() => {})
  const [kind, setKind] = useState<ShiftStateKind | 'loading'>('loading')
  const [error, setError] = useState<string | null>(null)
  const [slot, setSlot] = useState<'Pagi' | 'Sore'>('Pagi')
  const [incoming, setIncoming] = useState<number | null>(0)
  const [holders, setHolders] = useState<KrmItem[]>([])
  const [holdersError, setHoldersError] = useState(false)
  const [counts, setCounts] = useState<Record<number, number | null>>({})
  const [floatCash, setFloatCash] = useState<number | null>(0)
  const [submitting, setSubmitting] = useState(false)
  const [pending, setPending] = useState<PendingMutation<OpenShiftRequest> | null>(null)
  const [checkingEvidence, setCheckingEvidence] = useState(false)
  const [evidenceText, setEvidenceText] = useState<string | null>(null)
  const [evidenceFailed, setEvidenceFailed] = useState(false)
  const [manualOutcome, setManualOutcome] = useState<ManualOutcome | null>(null)
  const [evidenceOutcome, setEvidenceOutcome] = useState<ManualOutcome | null>(null)
  const [attested, setAttested] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  const [result, setResult] = useState<OpenShiftResponse | null>(null)
  const locked = pending !== null

  const applyPendingFields = useCallback((payload: OpenShiftRequest) => {
    setSlot(payload.slot); setIncoming(payload.incoming); setFloatCash(payload.float_cash)
    const next: Record<number, number | null> = {}
    for (const c of payload.inventory_counts ?? []) next[c.catalog_id] = c.physical_quantity
    if (next[5] == null && payload.physical != null) next[5] = payload.physical
    setCounts(next)
  }, [])

  const refresh = useCallback(async () => {
    const owner = currentPendingOwner()
    const existing = owner ? readPendingMutation<OpenShiftRequest>(owner, 'open-shift') : null
    if (existing) {
      setPending(existing)
      applyPendingFields(existing.payload)
    }
    setKind('loading')
    const [state, holdersRes] = await Promise.all([fetchShiftState(), listKrmItems().catch(() => null)])
    if (holdersRes && Array.isArray(holdersRes.catalog)) {
      setHolders(holdersRes.catalog)
      setHoldersError(false)
    } else {
      setHolders([])
      setHoldersError(true)
    }
    setKind(state.kind)
    // State hasil baca tidak pernah membuka kunci mutasi yang belum pasti.
  }, [applyPendingFields])

  useEffect(() => { void refresh() }, [refresh])

  const clearLockedMutation = () => {
    if (pending) clearPendingMutation(pending.owner, 'open-shift')
    setPending(null)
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
        const matches = state.active.slot === pending.payload.slot
        setEvidenceOutcome(matches ? 'recorded' : null)
        setEvidenceText(matches
          ? `Bukti pembukaan: Shift milik Anda sudah aktif (#${state.active.id}, slot ${state.active.slot}).`
          : `Bukti pembukaan tidak cocok: shift aktif Anda #${state.active.id} berslot ${state.active.slot}, sedangkan operasi asli berslot ${pending.payload.slot}.`)
      } else if (state.kind === 'none') {
        setEvidenceOutcome('not_recorded')
        setEvidenceText('Bukti pembukaan: Tidak ada shift aktif milik Anda pada pemeriksaan terakhir.')
      } else {
        setEvidenceText('Bukti pembukaan tidak dapat disimpulkan karena shift aktif milik operator lain.')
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
    setSlot('Pagi'); setIncoming(0); setCounts({}); setFloatCash(0)
    setNotice('Rekonsiliasi manual selesai. Formulir kosong aktif kembali; tidak ada pengiriman ulang operasi lama.')
    void refresh()
  }

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (locked || submitting) return
    if (kind !== 'none') return
    if (incoming === null || floatCash === null) {
      setError('Lengkapi semua field.')
      return
    }
    if (holders.length === 0 || holders.some((h) => counts[h.id] == null || !isSafeIntegerValue(counts[h.id]) || (counts[h.id] as number) < 0)) {
      setError('Lengkapi hitungan fisik semua stock holder. Nilai kosong tidak dianggap sebagai observasi.')
      return
    }
    const owner = currentPendingOwner()
    if (!owner) { setError('Sesi tidak berlaku. Silakan masuk kembali.'); return }
    const inventoryCounts = holders
      .map((h) => ({ catalog_id: h.id, physical_quantity: counts[h.id] as number }))
      .sort((a, b) => a.catalog_id - b.catalog_id)
    const payload: OpenShiftRequest = { slot, incoming, physical: counts[5] ?? null, inventory_counts: inventoryCounts, float_cash: floatCash }
    const record = writePendingMutation(owner, { kind: 'open-shift', owner, payload: freezeExactPayload(payload) })
    if (record.storageFailed) { setError('Penyimpanan pengaman hasil tidak tersedia, jadi pembukaan shift tidak dikirim. Muat ulang tab lalu coba lagi.'); return }
    setPending(record)
    setEvidenceText(null); setEvidenceFailed(false); setManualOutcome(null); setEvidenceOutcome(null); setAttested(false)
    setSubmitting(true)
    setError(null); setNotice(null)
    try {
      const res = await openShift(record.payload)
      if (!res) {
        clearPendingMutation(owner, 'open-shift'); setPending(null)
        setError('Sesi tidak berlaku. Silakan masuk kembali.')
        return
      }
      if (!isSafeIntegerValue(res.stock) || res.stock < 0) throw new Error('Respons server tidak lengkap untuk pembukaan shift.')
      clearPendingMutation(owner, 'open-shift'); setPending(null)
      setResult(res)
      await refresh()
    } catch (e) {
      if (classifyMutationOutcome(e) === 'definitive') {
        clearPendingMutation(owner, 'open-shift'); setPending(null)
        setError(mutationErrorMessage(e, 'Gagal membuka shift.'))
      } else {
        setError('Pembukaan shift ini belum memiliki hasil pasti. Operasi asli tetap terkunci sampai direkonsiliasi.')
      }
    } finally {
      setSubmitting(false)
    }
  }

  if (kind === 'loading') {
    return (
      <div>
        <Header title="Buka Shift" onMenuToggle={toggleDrawer} />
        <main className="p-gutter-lg"><LoadingSkeleton rows={6} /></main>
      </div>
    )
  }

  return (
    <div>
      <Header title={kind === 'own' ? 'Shift Aktif' : 'Buka Shift'} shiftStatus={kind === 'own' ? 'active' : kind === 'other' ? 'other' : 'inactive'} onMenuToggle={toggleDrawer} />
      <main className="p-gutter-lg flex flex-col gap-gutter-md max-w-2xl">
        {result && (
          <Alert
            title="Shift berhasil dibuka"
            variant="success"
            message={`Stok sistem setelah pembukaan: ${result.stock} pcs.`}
            dismissible
            onDismiss={() => setResult(null)}
          />
        )}
        {error && <Alert title="Gagal membuka shift" variant="error" message={error} dismissible onDismiss={() => setError(null)} />}
        {notice && <Alert title="Rekonsiliasi selesai" variant="success" message={notice} dismissible onDismiss={() => setNotice(null)} />}
        {pending && (
          <PendingMutationPanel
            title="Hasil pembukaan shift belum pasti"
            summary={`Slot ${pending.payload.slot} · kiriman ${pending.payload.incoming} pcs · fisik ${(pending.payload.inventory_counts?.find((c) => c.catalog_id === 5)?.physical_quantity ?? pending.payload.physical ?? '—')} pcs (${pending.payload.inventory_counts?.length ?? 1} holder) · kas ${formatCurrency(pending.payload.float_cash)}.`}
            checkLabel="Periksa bukti pembukaan"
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
            <Alert title="Status shift tidak dapat dimuat" variant="warning" message="Formulir pembukaan tidak ditampilkan karena status server belum pasti. Periksa status sebelum melanjutkan." />
            <Button type="button" variant="primary" onClick={() => void refresh()}>Periksa Status Server</Button>
          </>
        )}

        {kind === 'other' && (
          <Alert title="Shift aktif milik operator lain" variant="info" message="Operasional shift milik operator lain tidak dapat diubah dari akun ini. Kembali ke dashboard untuk status Anda." />
        )}

        {kind === 'own' && (
          <>
            <Alert title="Masih ada shift aktif" variant="info" message="Shift Anda sudah aktif. Terima kiriman atau tutup shift bila selesai." />
            <div className="flex flex-wrap gap-gutter-sm">
              <Button variant="secondary" onClick={() => navigate('/inventory/delivery')}>Terima Kiriman Stok</Button>
              <Button variant="outline" onClick={() => navigate('/inventory/close')}>Tutup Shift</Button>
            </div>
          </>
        )}

        {(kind === 'none' || (pending && kind !== 'unavailable')) && (
          <>
            <p className="font-body text-body-sm text-on-surface-variant">
              Stok pembuka diambil dari stok sistem terkini ditambah kiriman masuk. Kas fisik pembuka non-negatif.
            </p>
            <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-md">
              <fieldset disabled={locked || submitting} className="contents">
              <FormField label="Slot shift" required>
                <select
                  value={slot}
                  onChange={(e) => setSlot(e.target.value as 'Pagi' | 'Sore')}
                  className="input-field min-h-[44px]"
                  aria-label="Slot shift"
                >
                  <option value="Pagi">Pagi</option>
                  <option value="Sore">Sore</option>
                </select>
              </FormField>
              <FormField label="Kiriman masuk (pcs)" required>
                <IntegerInput label="" value={incoming} onChange={setIncoming} min={0} placeholder="0" required aria-label="Kiriman masuk" data-testid="open-incoming" />
              </FormField>
              {holdersError && holders.length === 0 && (
                <Alert title="Stock holder tidak dapat dimuat" variant="warning" message="Daftar stock holder independent tidak tersedia, jadi hitungan fisik tidak dapat diisi dan pembukaan shift diblokir. Periksa status server lalu coba lagi." />
              )}
              {holders.map((h) => (
                <FormField key={h.id} label={`Stok fisik ${h.name} (${h.unit})`} required>
                  <IntegerInput label="" value={counts[h.id] ?? null} onChange={(v) => setCounts((prev) => ({ ...prev, [h.id]: v }))} min={0} placeholder="" required aria-label={`Stok fisik ${h.name}`} data-testid={h.id === 5 ? 'open-physical' : `open-physical-${h.id}`} />
                </FormField>
              ))}
              <FormField label="Kas pembuka (Rp)" required>
                <CurrencyInput label="" value={floatCash} onChange={setFloatCash} min={0} placeholder="0" required aria-label="Kas pembuka" data-testid="open-float" />
              </FormField>
              <div className="flex gap-gutter-sm">
                <Button type="submit" variant="primary" loading={submitting} disabled={submitting || locked}>Buka Shift</Button>
                <Button type="button" variant="ghost" onClick={() => navigate('/dashboard')}>Batal</Button>
              </div>
              </fieldset>
            </form>
          </>
        )}
      </main>
    </div>
  )
}
