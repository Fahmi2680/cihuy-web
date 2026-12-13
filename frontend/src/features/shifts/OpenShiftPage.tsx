// F3-A: Buka shift operasional (SCR-K-04).
import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { openShift, type OpenShiftResponse } from '@/api/client'
import { fetchActiveShift, type ActiveShift } from '@/features/f3/activeShift'
import { Button, FormField, IntegerInput, CurrencyInput, Alert, LoadingSkeleton, StatusBadge } from '@/components/ui'

export function OpenShiftPage() {
  const navigate = useNavigate()
  const [active, setActive] = useState<ActiveShift | null | undefined>(undefined)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [slot, setSlot] = useState<'Pagi' | 'Sore'>('Pagi')
  const [incoming, setIncoming] = useState<number | null>(0)
  const [physical, setPhysical] = useState<number | null>(0)
  const [floatCash, setFloatCash] = useState<number | null>(0)
  const [submitting, setSubmitting] = useState(false)
  const [result, setResult] = useState<OpenShiftResponse | null>(null)

  const refresh = useCallback(async () => {
    setLoading(true)
    try {
      setActive(await fetchActiveShift())
    } catch {
      setActive(null)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { void refresh() }, [refresh])

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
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
      setError(e instanceof Error ? e.message : 'Gagal membuka shift.')
    } finally {
      setSubmitting(false)
    }
  }

  if (loading) return <LoadingSkeleton rows={6} />

  if (active) {
    return (
      <div className="p-gutter-lg flex flex-col gap-gutter-md max-w-2xl">
        <h1 className="font-headline text-headline-lg">Shift Aktif</h1>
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
        <Alert
          title="Masih ada shift aktif"
          variant="info"
          message={`Slot ${active.slot} milik ${active.user}. Selesaikan shift atau terima kiriman terlebih dahulu.`}
        />
        <div className="flex flex-wrap gap-gutter-sm">
          <Button variant="secondary" onClick={() => navigate('/inventory/delivery')}>Terima Kiriman Stok</Button>
          <Button variant="outline" onClick={() => navigate('/inventory/close')}>Tutup Shift</Button>
        </div>
      </div>
    )
  }

  return (
    <div className="p-gutter-lg flex flex-col gap-gutter-md max-w-2xl">
      <div className="flex items-center gap-gutter-sm">
        <h1 className="font-headline text-headline-lg">Buka Shift</h1>
        <StatusBadge variant="info">SCR-K-04</StatusBadge>
      </div>
      <p className="font-body text-body-sm text-on-surface-variant">
        Stok pembuka diambil dari stok sistem terkini ditambah kiriman masuk. Kas fisik pembuka non-negatif.
      </p>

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

      <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-md">
        <FormField label="Slot shift" required>
          <select
            value={slot}
            onChange={(e) => setSlot(e.target.value as 'Pagi' | 'Sore')}
            className="input-field min-h-[44px]"
            aria-label="Slot shift"
          >
            <option value="Pagi">Pagi (08.00–14.00)</option>
            <option value="Sore">Sore (14.00–22.00)</option>
          </select>
        </FormField>
        <FormField label="Kiriman masuk (pcs)" required>
          <IntegerInput
            label=""
            value={incoming}
            onChange={setIncoming}
            min={0}
            placeholder="0"
            required
            aria-label="Kiriman masuk"
            data-testid="open-incoming"
          />
        </FormField>
        <FormField label="Stok fisik pembuka (pcs)" required>
          <IntegerInput
            label=""
            value={physical}
            onChange={setPhysical}
            min={0}
            placeholder="0"
            required
            aria-label="Stok fisik pembuka"
            data-testid="open-physical"
          />
        </FormField>
        <FormField label="Kas pembuka (Rp)" required>
          <CurrencyInput
            label=""
            value={floatCash}
            onChange={setFloatCash}
            min={0}
            placeholder="0"
            required
            aria-label="Kas pembuka"
            data-testid="open-float"
          />
        </FormField>
        <div className="flex gap-gutter-sm">
          <Button type="submit" variant="primary" loading={submitting} disabled={submitting}>
            Buka Shift
          </Button>
          <Button type="button" variant="ghost" onClick={() => navigate('/dashboard')}>Batal</Button>
        </div>
      </form>
    </div>
  )
}
