import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react'
import { LoginPage } from '@/features/auth/LoginPage'
import { authenticate, getAuthState, subscribe } from '@/auth/store'

vi.mock('@/auth/store', async (importOriginal) => {
  const actual = await importOriginal() as typeof import('@/auth/store')
  return { ...actual, authenticate: vi.fn(), subscribe: vi.fn(), getAuthState: vi.fn() }
})

beforeEach(() => {
  vi.mocked(getAuthState).mockReturnValue({ user: '', role: null, authenticated: false, loading: false })
  vi.mocked(authenticate).mockResolvedValue({ ok: true, user: '', role: 'kasir' })
  vi.mocked(subscribe).mockImplementation((listener: any) => {
    listener({ user: '', role: null, authenticated: false, loading: false }, 'unauthenticated')
    return () => {}
  })
})

afterEach(() => vi.restoreAllMocks())

describe('LoginPage — F2-UI-01..06 regression', () => {
  it('renders both inputs with equal full width and 44px touch height', () => {
    render(<LoginPage onAuthenticated={vi.fn()} />)
    const user = screen.getByPlaceholderText(/Contoh: kasir.pagi/i)
    const pass = screen.getByPlaceholderText(/Masukkan kata sandi/i)
    expect(user).toHaveClass('w-full')
    expect(user).toHaveClass('min-h-[44px]')
    expect(pass).toHaveClass('w-full')
    expect(pass).toHaveClass('min-h-[44px]')
    expect(user).toHaveAttribute('required')
    expect(pass).toHaveAttribute('required')
  })

  it.each([
    ['Username', 'username-input', 'Contoh: kasir.pagi'],
    ['Kata Sandi', 'kata-sandi-input', 'Masukkan kata sandi'],
  ])('menandai %s wajib tanpa mengubah nama aksesibelnya', (name, id, placeholder) => {
    render(<LoginPage onAuthenticated={vi.fn()} />)
    const input = screen.getByPlaceholderText<HTMLInputElement>(placeholder)
    expect(input).toHaveAttribute('id', id)
    expect(input).toBeRequired()
    expect(input).toHaveAccessibleName(name)
    const marker = within(input.labels![0]).getByText('*', { exact: true })
    expect(marker).toBeVisible()
    expect(marker).toHaveAttribute('aria-hidden', 'true')
    expect(marker).toHaveClass('text-error')
    expect(screen.queryByText(/<span/)).not.toBeInTheDocument()
  })

  it('renders full-width login button with loading/disabled and blocks duplicate submits', async () => {
    vi.mocked(authenticate).mockImplementation(() => new Promise(() => {}))
    render(<LoginPage onAuthenticated={vi.fn()} />)
    const btn = screen.getByRole('button', { name: /^masuk$/i })
    expect(btn).toHaveClass('w-full')
    expect(btn).toHaveClass('min-h-[44px]')
    expect(btn).not.toBeDisabled()
    fireEvent.click(btn)
    await waitFor(() => expect(btn).toBeDisabled())
    expect(authenticate).toHaveBeenCalledTimes(1)
    fireEvent.click(btn)
    expect(authenticate).toHaveBeenCalledTimes(1)
  })

  it('renders dismissible error alert with top-right close button', async () => {
    vi.mocked(authenticate).mockRejectedValue({ type: 'INVALID_CREDENTIALS', message: 'x' })
    render(<LoginPage onAuthenticated={vi.fn()} />)
    fireEvent.click(screen.getByRole('button', { name: /^masuk$/i }))
    await waitFor(() => expect(screen.getByText(/tidak sesuai/)).toBeVisible())
    const dismiss = screen.getByTestId('alert-dismiss-button')
    expect(dismiss).toHaveAttribute('aria-label', 'Tutup peringatan')
    fireEvent.click(dismiss)
    await waitFor(() => expect(screen.queryByText(/tidak sesuai/)).not.toBeInTheDocument())
  })

  it('does not expose internal SCR identifier in UI', () => {
    render(<LoginPage onAuthenticated={vi.fn()} />)
    expect(screen.queryByText(/SCR-K-01/)).not.toBeInTheDocument()
  })
})
