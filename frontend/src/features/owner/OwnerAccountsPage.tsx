// F5-05: owner-only cashier account management (list/add/deactivate).
import { useCallback, useEffect, useState } from 'react'
import { useOutletContext } from 'react-router-dom'
import {
  listCashiers,
  addCashier,
  updateCashier,
  type CashierItem,
} from '@/features/f3/api'
import {
  Button,
  Alert,
  LoadingSkeleton,
  EmptyState,
  StatusBadge,
  SummaryCard,
} from '@/components/ui'
import { PasswordModal } from '@/features/auth/PasswordModal'
import { Header } from '@/components/layout/Header'

const errorMessage = (error: unknown): string => {
  if (error && typeof error === 'object' && 'message' in error) {
    const message = (error as { message?: unknown }).message
    if (typeof message === 'string' && message) return message
  }
  return 'Permintaan gagal. Coba kembali.'
}

export function OwnerAccountsPage() {
  const context = useOutletContext<{ toggleDrawer: () => void }>()
  const toggleDrawer = context?.toggleDrawer ?? (() => {})
  const [cashiers, setCashiers] = useState<CashierItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [user, setUser] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState<'owner' | 'kasir'>('kasir')
  const [submitting, setSubmitting] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)
  const [resetUser, setResetUser] = useState<string | null>(null)
  const [toggling, setToggling] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const data = await listCashiers()
      if (!data) throw new Error('Gagal memuat daftar akun.')
      setCashiers(data.cashiers)
      setError(null)
    } catch {
      setError('Gagal memuat daftar akun.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const submitAdd = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const name = user.trim()
    if (!name) {
      setActionError('Nama akun wajib diisi.')
      return
    }
    if (password.length < 8) {
      setActionError('Kata sandi minimal 8 karakter.')
      return
    }
    setSubmitting(true)
    setActionError(null)
    try {
      const result = await addCashier(name, password, role)
      if (!result) throw new Error('Permintaan gagal.')
      setNotice(`Akun ${result.user} (${result.role}) dibuat.`)
      setUser('')
      setPassword('')
      setRole('kasir')
      await load()
    } catch (caught) {
      setActionError(errorMessage(caught))
    } finally {
      setSubmitting(false)
    }
  }

  const toggle = async (account: CashierItem) => {
    setToggling(account.user)
    setActionError(null)
    try {
      const result = await updateCashier(account.user, !account.is_active)
      if (!result) throw new Error('Permintaan gagal.')
      setNotice(
        result.is_active
          ? `Akun ${result.user} diaktifkan.`
          : `Akun ${result.user} dinonaktifkan.`,
      )
      await load()
    } catch (caught) {
      setActionError(errorMessage(caught))
    } finally {
      setToggling(null)
    }
  }

  if (loading) return <LoadingSkeleton rows={8} />

  const active = cashiers.filter((row) => row.is_active === 1).length
  const owners = cashiers.filter(
    (row) => row.role === 'owner' && row.is_active === 1,
  ).length

  return (
    <div>
      <Header title="Manajemen Akun Owner/Kasir" onMenuToggle={toggleDrawer} />
      <main className="p-gutter-lg flex flex-col gap-gutter-md max-w-5xl">
        {error && (
          <Alert
            title="Gagal memuat"
            variant="error"
            message={error}
            dismissible
            onDismiss={() => setError(null)}
          />
        )}
        {notice && (
          <Alert
            title="Selesai"
            variant="success"
            message={notice}
            dismissible
            onDismiss={() => setNotice(null)}
          />
        )}
        {actionError && (
          <Alert title="Tindakan gagal" variant="error" message={actionError} />
        )}

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-gutter-sm">
          <SummaryCard
            label="Total akun"
            value={`${cashiers.length}`}
            icon="people"
          />
          <SummaryCard
            label="Akun aktif"
            value={`${active}`}
            icon="check_circle"
            variant={active > 0 ? 'success' : 'warning'}
          />
          <SummaryCard
            label="Owner aktif"
            value={`${owners}`}
            icon="admin_panel_settings"
            variant={owners > 0 ? 'success' : 'warning'}
          />
        </div>

        <section className="flex flex-col gap-gutter-sm">
          <div className="flex items-center gap-gutter-sm">
            <h2 className="font-title text-title-lg">Tambah akun</h2>
            <span className="font-body text-body-sm text-on-surface-variant">
              Owner-only
            </span>
          </div>
          <form
            onSubmit={submitAdd}
            className="grid grid-cols-1 gap-gutter-sm rounded-lg border border-border-outline-variant bg-surface-container-low p-gutter-md sm:grid-cols-4 sm:items-end"
          >
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
              Nama akun
              <input
                value={user}
                onChange={(e) => setUser(e.target.value)}
                className="input-field min-h-[44px] w-full"
                autoComplete="username"
                required
              />
            </label>
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
              Kata sandi (minimal 8)
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="input-field min-h-[44px] w-full"
                autoComplete="new-password"
                minLength={8}
                required
              />
            </label>
            <label className="flex flex-col gap-gutter-xs font-body text-body-sm">
              Peran
              <select
                value={role}
                onChange={(e) => setRole(e.target.value as 'owner' | 'kasir')}
                className="input-field min-h-[44px] w-full"
              >
                <option value="kasir">Kasir</option>
                <option value="owner">Owner</option>
              </select>
            </label>
            <Button
              type="submit"
              variant="primary"
              loading={submitting}
              disabled={submitting}
            >
              Tambah akun
            </Button>
          </form>
        </section>

        <section className="flex flex-col gap-gutter-sm">
          <div className="flex items-center gap-gutter-sm">
            <h2 className="font-title text-title-lg">Daftar akun</h2>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void load()}
              disabled={loading}
            >
              Perbarui
            </Button>
          </div>
          {cashiers.length === 0 ? (
            <EmptyState
              icon="people"
              title="Belum ada akun"
              description="Tambah akun owner atau kasir melalui form di atas."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-body-sm">
                <thead>
                  <tr className="text-left font-label text-label-md text-on-surface-variant">
                    <th className="py-gutter-xs">Nama akun</th>
                    <th className="py-gutter-xs">Peran</th>
                    <th className="py-gutter-xs">Status</th>
                    <th className="py-gutter-xs">Shift aktif</th>
                    <th className="py-gutter-xs">Aksi</th>
                  </tr>
                </thead>
                <tbody>
                  {cashiers.map((row) => (
                    <tr
                      key={row.user}
                      className="border-t border-border-outline-variant"
                    >
                      <td className="py-gutter-sm">{row.user}</td>
                      <td className="py-gutter-sm">
                        {row.role === 'owner' ? 'Owner' : 'Kasir'}
                      </td>
                      <td className="py-gutter-sm">
                        <StatusBadge
                          variant={row.is_active === 1 ? 'success' : 'neutral'}
                        >
                          {row.is_active === 1 ? 'Aktif' : 'Nonaktif'}
                        </StatusBadge>
                      </td>
                      <td className="py-gutter-sm">
                        {row.active_shift === 1 ? 'Ada' : '—'}
                      </td>
                      <td className="py-gutter-sm">
                        <Button
                          variant={row.is_active === 1 ? 'outline' : 'primary'}
                          size="sm"
                          loading={toggling === row.user}
                          disabled={
                            toggling !== null ||
                            (row.role === 'owner' &&
                              row.is_active === 1 &&
                              owners <= 1)
                          }
                          onClick={() => void toggle(row)}
                        >
                          {row.is_active === 1 ? 'Nonaktifkan' : 'Aktifkan'}
                        </Button>
                        {row.role === 'kasir' && (
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            disabled={toggling !== null || submitting}
                            onClick={() => {
                              setNotice(null)
                              setActionError(null)
                              setResetUser(row.user)
                            }}
                          >
                            Reset Kata Sandi
                          </Button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <p className="font-body text-body-sm text-on-surface-variant">
            Hanya owner yang dapat mengelola akun. Kasir tidak memiliki akses ke
            halaman ini.
          </p>
        </section>
      </main>
      {resetUser !== null && (
        <PasswordModal
          onClose={() => setResetUser(null)}
          reset={{
            user: resetUser,
            onSuccess: () => {
              setNotice(`Kata sandi ${resetUser} berhasil direset.`)
              setResetUser(null)
            },
          }}
        />
      )}
    </div>
  )
}
