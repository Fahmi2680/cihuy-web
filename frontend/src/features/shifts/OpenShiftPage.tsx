// F3-A: Buka shift operasional (AUD-08/AUD-09/AUD-10).
import { useCallback, useEffect, useState } from 'react'
import { useNavigate, useOutletContext } from 'react-router-dom'
import { openShift, isApiError, type OpenShiftResponse } from '@/api/client'
import { fetchShiftState, type ShiftStateKind } from '@/features/f3/activeShift'
import { Button, FormField, IntegerInput, CurrencyInput, Alert, LoadingSkeleton } from '@/components/ui'
import { Header } from '@/components/layout/Header'

export function OpenShiftPage() {
  const navigate = useNavigate()
  const context = useOutletContext<{ toggleDrawer: () => void }>()
  const toggleDrawer = context?.toggleDrawer ?? (() => {})
  const [kind, setKind] = useState<ShiftStateKind | 'loading'>('loading')
  const [error, setError] = useState<string | null>(null)
  const [slot, setSlot] = useState<'Pagi' | 'Sore'>('Pagi')
  const [incoming, setIncoming] = useState<number | null>(0)
  const [physical, setPhysical] = useState<number | null>(0)
  const [floatCash, setFloatCash] = useState<number | null>(0)
  const [submitting, setSubmitting] = useState(false)
  const [uncertain, setUncertain] = useState(false)
  const [result, setResult] = useState<OpenShiftResponse | null>(null)

  const refresh = useCallback(async () => {
    setKind('loading')
    const state = await fetchShiftState()
    setKind(state.kind)
    if (state.kind !== 'unavailable') setUncertain(false)
  }, [])

  useEffect(() => { void refresh() }, [refresh])

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (kind !== 'none') return
    if (incoming === null || physical === null || floatCash === null) {
      setError('Lengkapi semua field.')
      return
    }
    setSubmitting(true)
    setError(null)
    try {
      const res = await openShift({ slot, incoming, physical, float_cash: floatCash })
      if (!res) {
        setError('Sesi tidak berlaku. Silakan masuk kembali.')
        return
      }
      setResult(res)
      await refresh()
    } catch (e) {
      if (isApiError(e) && e.type === 'BACKEND_UNAVAILABLE') {
        setUncertain(true)
        setError('Hasil pembukaan shift belum pasti karena gangguan jaringan. Periksa status server sebelum mengirim ulang.')
      } else {
        setError(e instanceof Error ? e.message : 'Gagal membuka shift.')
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

        {kind === 'none' && (
          <>
            <p className="font-body text-body-sm text-on-surface-variant">
              Stok pembuka diambil dari stok sistem terkini ditambah kiriman masuk. Kas fisik pembuka non-negatif.
            </p>
            {uncertain && (
              <Alert
                title="Hasil belum pasti"
                variant="warning"
                message="Data yang Anda isi dipertahankan. Periksa status server terlebih dahulu; jangan mengirim ulang sampai status jelas."
              />
            )}
            <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-md">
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
              <FormField label="Stok fisik pembuka (pcs)" required>
                <IntegerInput label="" value={physical} onChange={setPhysical} min={0} placeholder="0" required aria-label="Stok fisik pembuka" data-testid="open-physical" />
              </FormField>
              <FormField label="Kas pembuka (Rp)" required>
                <CurrencyInput label="" value={floatCash} onChange={setFloatCash} min={0} placeholder="0" required aria-label="Kas pembuka" data-testid="open-float" />
              </FormField>
              {uncertain ? (
                <Button type="button" variant="primary" onClick={() => void refresh()}>Periksa Status Server</Button>
              ) : (
                <div className="flex gap-gutter-sm">
                  <Button type="submit" variant="primary" loading={submitting} disabled={submitting}>Buka Shift</Button>
                  <Button type="button" variant="ghost" onClick={() => navigate('/dashboard')}>Batal</Button>
                </div>
              )}
            </form>
          </>
        )}
      </main>
    </div>
  )
}
