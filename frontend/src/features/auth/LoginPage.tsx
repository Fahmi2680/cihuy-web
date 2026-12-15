/**
 * Login page — SCR-K-01 (Stitch design reference).
 * Login form with username, kata sandi, password visibility toggle,
 * loading state, invalid credentials, rate-limited, server unavailable.
 * All user-facing labels in Indonesian.
 */

import { useEffect, useState } from 'react'
import Button from '@/components/ui/Button'
import TextInput from '@/components/ui/TextInput'
import { PasswordInput } from '@/components/ui/PasswordInput'
import { Alert } from '@/components/ui/Alert'
import { authenticate, getAuthState, subscribe } from '@/auth/store'
import logo from '@/assets/logo.jpg'

interface LoginPageProps {
  onAuthenticated: (role: 'owner' | 'kasir') => void
  showNetworkError?: boolean
}

export function LoginPage({ onAuthenticated, showNetworkError = false }: LoginPageProps) {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [serverError, setServerError] = useState<boolean>(showNetworkError);

  const [authState, setAuthState] = useState(getAuthState())

  const handleSubmit = async (e: React.FormEvent) => {
      e.preventDefault();
      setError(null);
      setServerError(false);
      setLoading(true);

      try {
        await authenticate(username, password);
        // onAuthenticated callback handles redirect via subscribe
      } catch (err: any) {
        // Failed login restores form to usable state
        setLoading(false);
        if (err.type === 'RATE_LIMITED') {
          setError('Terlalu banyak percobaan masuk. Coba lagi nanti.');
        } else if (err.type === 'BACKEND_UNAVAILABLE' || err.type === 'NETWORK') {
          setServerError(true);
          setError('Server tidak dapat dijangkau. Periksa jaringan Wi-Fi toko lalu coba masuk kembali.');
        } else if (err.code === 'bootstrap_stale') {
          setError('Sesi lama tidak berlaku. Silakan masuk kembali dengan akun Anda.')
        } else if (err.type === 'UNAUTHENTICATED' || err.type === 'INVALID_CREDENTIALS') {
          setError('Username atau kata sandi tidak sesuai. Pastikan akun Kasir Pagi, Kasir Sore, atau Owner sudah benar.')
        } else {
          setError('Gagal masuk ke sistem. Coba lagi.');
        }
      }
  }

  useEffect(() => {
    const unsub = subscribe((s) => {
      setAuthState(s)
      if (s.authenticated && !s.loading) {
        onAuthenticated(s.role as 'owner' | 'kasir')
      }
    })
    return unsub
  }, [onAuthenticated])

  if (authState.loading) {
    return (
      <div className="min-h-[1024px] flex flex-col justify-between px-gutter-md py-gutter-lg sm:px-gutter-lg bg-surface text-on-surface font-body antialiased">
        <main className="w-full max-w-[420px] mx-auto my-gutter-lg">
          <section className="bg-surface-lowest border border-border-outline-variant rounded-lg p-gutter-lg sm:p-gutter-xl shadow-sm flex flex-col gap-gutter-lg">
            <header className="flex flex-col items-center text-center gap-gutter-md">
              <div className="w-32 h-32 rounded-md bg-surface-lowest border border-border-outline-variant p-gutter-xs flex items-center justify-center overflow-hidden">
                <img src={logo} alt="Logo Dimsum Mentai Cihuy" className="w-full h-full object-contain" />
              </div>
              <div className="flex flex-col gap-gutter-xs">
                <h1 className="font-headline text-headline-lg text-on-surface text-balance">Dimsum Mentai Cihuy</h1>
                <p className="font-body text-body-md text-on-surface-variant">Sistem POS &amp; Inventori</p>
                <div className="pt-gutter-xs flex items-center justify-center">
                  <span className="inline-flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs rounded-full bg-surface-container-low border border-border-outline-variant text-on-surface-variant">
                    <span className="material-symbols-outlined text-[16px] text-primary" aria-hidden="true">storefront</span>
                    <span data-design-text-token="label-md" className="font-label text-label-md">Cabang Plaju</span>
                  </span>
                </div>
              </div>
            </header>
            <div className="flex items-center justify-center py-gutter-xl">
              <div className="h-4 w-24 rounded-sm bg-surface-container animate-pulse" />
            </div>
          </section>
        </main>
      </div>
    );
  }

  return (
    <div className="min-h-[1024px] flex flex-col justify-between px-gutter-md py-gutter-lg sm:px-gutter-lg bg-surface text-on-surface font-body antialiased">
      <main className="w-full max-w-[420px] mx-auto my-gutter-lg">
        <section className="bg-surface-lowest border border-border-outline-variant rounded-lg p-gutter-lg sm:p-gutter-xl shadow-sm flex flex-col gap-gutter-lg">
          <header className="flex flex-col items-center text-center gap-gutter-md">
            <div className="w-32 h-32 rounded-md bg-surface-lowest border border-border-outline-variant p-gutter-xs flex items-center justify-center overflow-hidden">
              <img src={logo} alt="Logo Dimsum Mentai Cihuy" className="w-full h-full object-contain" />
            </div>
            <div className="flex flex-col gap-gutter-xs">
              <h1 className="font-headline text-headline-lg text-on-surface text-balance">Dimsum Mentai Cihuy</h1>
              <p className="font-body text-body-md text-on-surface-variant">Sistem POS &amp; Inventori</p>
              <div className="pt-gutter-xs flex items-center justify-center">
                <span className="inline-flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs rounded-full bg-surface-container-low border border-border-outline-variant text-on-surface-variant">
                  <span className="material-symbols-outlined text-[16px] text-primary" aria-hidden="true">storefront</span>
                  <span data-design-text-token="label-md" className="font-label text-label-md">Cabang Plaju</span>
                </span>
              </div>
            </div>
          </header>

          {serverError && (
            <Alert
              variant="error"
              title="Server tidak dapat dijangkau"
              message="Koneksi ke server Cabang Plaju sedang terputus. Periksa jaringan Wi-Fi toko lalu coba masuk kembali."
              dismissible
              onDismiss={() => setServerError(false)}
              icon="cloud_off"
            />
          )}

          {error && (
            <Alert
              variant="error"
              title="Gagal masuk ke sistem"
              message={error}
              dismissible
              onDismiss={() => setError(null)}
              icon="error"
            />
          )}

          <form onSubmit={handleSubmit} className="flex flex-col gap-gutter-md" noValidate>
            <TextInput
              id="username-input"
              label="Username"
              icon="person"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="Contoh: kasir.pagi"
              autoComplete="username"
              error={error && error.includes('salah')}
              required
            />

            <PasswordInput
              label="Kata Sandi"
              value={password}
              onChange={(e) => setPassword(e)}
              required
            />

            <div className="pt-gutter-xs">
              <Button
                type="submit"
                variant="primary"
                size="default"
                className="w-full"
                loading={loading}
                disabled={loading}
              >
                <span className="hidden w-4 h-4 border-2 border-on-primary border-t-transparent rounded-full animate-spin" aria-hidden="true" />
                <span id="submit-label" data-design-text-token="label-lg" className="font-label text-label-lg">
                  {loading ? 'Memeriksa kredensial...' : 'Masuk'}
                </span>
              </Button>
            </div>
          </form>

          <footer className="pt-gutter-md border-t border-border-outline-variant flex items-center justify-between gap-gutter-sm">
          <span data-design-text-token="body-sm" className="font-body text-body-sm text-on-surface-variant">
            Aplikasi internal kasir &amp; owner
          </span>
          </footer>
        </section>
      </main>

      <footer className="w-full max-w-md mx-auto text-center">
        <p data-design-text-token="body-sm" className="font-body text-body-sm text-outline">
          Dimsum Mentai Cihuy — Cabang Plaju
        </p>
      </footer>
    </div>
  );
}
