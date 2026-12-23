import { useState } from 'react'
import { apiPost, isApiError } from '@/api/client'
import { clearRevokedSession } from '@/auth/store'
import { Button, Modal, PasswordInput } from '@/components/ui'

interface PasswordModalProps {
  onClose: () => void
  reset?: { user: string; onSuccess: () => void }
}

export function PasswordModal({ onClose, reset }: PasswordModalProps) {
  const currentLabel = reset ? 'Kata sandi Owner' : 'Kata sandi saat ini'
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [error, setError] = useState('')

  const [saving, setSaving] = useState(false)
  const cancel = () => { if (!saving) onClose() }

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    if (saving) return
    const length = Array.from(next).length
    if (!current.trim()) return setError(`${currentLabel} wajib diisi.`)
    if (!next.trim() || length < 12 || length > 128) {
      return setError('Gunakan 12–128 karakter, bukan hanya spasi.')
    }
    if (!reset && next === current) return setError('Kata sandi baru harus berbeda dari kata sandi saat ini.')
    if (next !== confirmation) return setError('Konfirmasi kata sandi tidak cocok.')
    setError('')
    setSaving(true)
    try {
      const payload = { current_password: current, new_password: next, confirm_password: confirmation }
      const result = await apiPost<{ ok: true }>(
        reset ? '/password-reset' : '/password-change',
        reset ? { ...payload, target_user: reset.user } : payload,
      )
      if (result?.ok !== true) {
        setError('Sesi tidak berlaku. Silakan masuk kembali.')
        return
      }
      if (reset) reset.onSuccess()
      else clearRevokedSession()
    } catch (cause) {
      const status = isApiError(cause) ? cause.status : 0
      if (status === 400) setError(`${currentLabel} salah atau kata sandi baru tidak valid.`)
      else if (status === 403) setError('Anda tidak memiliki izin untuk tindakan ini.')
      else if (status === 429) setError('Terlalu banyak percobaan. Coba lagi nanti.')
      else setError('Perubahan belum dapat dikonfirmasi. Periksa koneksi Anda.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal isOpen title={reset ? 'Reset Kata Sandi' : 'Ganti Kata Sandi'} onClose={cancel}>
      <form onSubmit={submit}>
        <fieldset disabled={saving} className="flex flex-col gap-gutter-md min-w-0">
          {reset && <p className="text-body-md break-all">Akun Kasir: <strong>{reset.user}</strong></p>}
          <p className="text-body-sm text-on-surface-variant">Gunakan 12–128 karakter untuk kata sandi baru.</p>
          <PasswordInput id="current_password" label={currentLabel} value={current} onChange={setCurrent} />
          <PasswordInput id="new_password" label="Kata sandi baru" autoComplete="new-password" value={next} onChange={setNext} />
          <PasswordInput id="confirm_password" label="Konfirmasi kata sandi baru" autoComplete="new-password" value={confirmation} onChange={setConfirmation} />
          {error && <p role="alert" className="text-body-sm text-error">{error}</p>}
          <div className="flex flex-col-reverse gap-gutter-sm sm:flex-row sm:justify-end">
            <Button type="button" variant="outline" onClick={cancel}>Batal</Button>
            <Button type="submit" loading={saving}>Simpan Perubahan</Button>
          </div>
        </fieldset>
      </form>
    </Modal>
  )
}
