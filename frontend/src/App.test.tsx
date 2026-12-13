import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest'
import { render, screen, waitFor, fireEvent, within } from '@testing-library/react'
import { act } from 'react'

vi.mock('@/features/cashier/CashierDashboard', () => ({
  CashierDashboard: () => <div data-testid="cashier-dashboard">Cashier Dashboard</div>,
}))
vi.mock('@/features/owner/OwnerDashboard', () => ({
  OwnerDashboard: () => <div data-testid="owner-dashboard">Owner Dashboard</div>,
}))
vi.mock('@/auth/store', async (importOriginal) => {
  const actual = await importOriginal() as typeof import('@/auth/store')
  return {
    ...actual,
    initAuth: vi.fn(),
    getAuthState: vi.fn(),
    getAuthStatus: vi.fn(),
    subscribe: vi.fn(),
    authenticate: vi.fn(),
    signOut: vi.fn(),
  }
})

import { AppRouter } from './App'
import {
  initAuth,
  getAuthState,
  getAuthStatus,
  subscribe,
  authenticate,
  signOut,
} from '@/auth/store'

let authListener: ((session: unknown, status: unknown) => void) | null = null

const unauthenticated = { user: '', role: 'kasir' as const, authenticated: false, loading: false }

beforeEach(() => {
  // Reset the browser location so previous tests' navigation does not leak
  window.history.replaceState(null, '', '/')
  authListener = null
  vi.mocked(getAuthState).mockReturnValue(unauthenticated)
  vi.mocked(getAuthStatus).mockReturnValue('unauthenticated')
  vi.mocked(initAuth).mockResolvedValue(unauthenticated)
  vi.mocked(authenticate).mockResolvedValue({ ok: true, user: '', role: 'kasir' })
  vi.mocked(signOut).mockResolvedValue(undefined)
  vi.mocked(subscribe).mockImplementation((listener: (session: unknown, status: unknown) => void) => {
    authListener = listener
    return () => {
      authListener = null
    }
  })
})

afterEach(() => {
  authListener = null
})

describe('AppRouter', () => {
  it('shows the login page when unauthenticated', async () => {
    render(<AppRouter />)
    await waitFor(() => expect(screen.getByLabelText(/Username/)).toBeInTheDocument())
    expect(screen.getByPlaceholderText(/Masukkan kata sandi/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Masuk/ })).toBeInTheDocument()
  })

  it('renders no dashboard and assumes no role while initializing', async () => {
    (getAuthStatus as any).mockReturnValue('initializing')
    render(<AppRouter />)
    expect(screen.queryByLabelText(/Username/)).not.toBeInTheDocument()
    expect(screen.queryByTestId('cashier-dashboard')).not.toBeInTheDocument()
    expect(screen.queryByTestId('owner-dashboard')).not.toBeInTheDocument()
  })

  it('redirects an authenticated owner to the owner dashboard', async () => {
    const owner = { user: 'Budi Santoso', role: 'owner' as const, authenticated: true, loading: false }
    vi.mocked(getAuthState).mockReturnValue(owner)
    vi.mocked(getAuthStatus).mockReturnValue('authenticated')
    vi.mocked(initAuth).mockResolvedValue(owner)

    render(<AppRouter />)
    await waitFor(() => expect(screen.getByTestId('owner-dashboard')).toBeInTheDocument())
    await waitFor(() => expect(window.location.pathname).toBe('/owner/dashboard'))
    expect(screen.getByRole('link', { name: /Dashboard/ })).toHaveAttribute('href', '/owner/dashboard')
    expect(screen.getByText(/Laporan/)).toBeInTheDocument()
  })

  it('redirects an authenticated kasir to the cashier dashboard', async () => {
    const kasir = { user: 'Kasir Pagi', role: 'kasir' as const, authenticated: true, loading: false }
    vi.mocked(getAuthState).mockReturnValue(kasir)
    vi.mocked(getAuthStatus).mockReturnValue('authenticated')
    vi.mocked(initAuth).mockResolvedValue(kasir)

    render(<AppRouter />)
    await waitFor(() => expect(screen.getByTestId('cashier-dashboard')).toBeInTheDocument())
    await waitFor(() => expect(window.location.pathname).toBe('/dashboard'))
    expect(screen.getByRole('link', { name: /Dashboard/ })).toHaveAttribute('href', '/dashboard')
    expect(screen.getByText(/Catat Penjualan/)).toBeInTheDocument()
  })

  it('does not assign an owner role to an unauthenticated user', async () => {
    render(<AppRouter />)
    await waitFor(() => expect(screen.getByLabelText(/Username/)).toBeInTheDocument())
    expect(screen.queryByTestId('owner-dashboard')).not.toBeInTheDocument()
    expect(screen.queryByText(/Laporan/)).not.toBeInTheDocument()
  })

  it('submits login and redirects to the role-based dashboard', async () => {
    vi.mocked(authenticate).mockResolvedValue({ ok: true, user: 'Budi', role: 'owner' })
    render(<AppRouter />)

    fireEvent.change(screen.getByLabelText(/Username/), { target: { value: 'Budi' } })
    fireEvent.change(screen.getByPlaceholderText(/Masukkan kata sandi/), { target: { value: 'rahasia123' } })
    fireEvent.click(screen.getByRole('button', { name: /Masuk/ }))

    await waitFor(() => expect(authenticate).toHaveBeenCalledWith('Budi', 'rahasia123'))

    act(() => {
      authListener?.({ user: 'Budi', role: 'owner' as const, authenticated: true, loading: false }, 'authenticated')
    })

    await waitFor(() => expect(screen.getByTestId('owner-dashboard')).toBeInTheDocument())
  })

  it('logs out through the shared shell confirmation and returns to login', async () => {
    const kasir = { user: 'Kasir Pagi', role: 'kasir' as const, authenticated: true, loading: false }
    vi.mocked(getAuthState).mockReturnValue(kasir)
    vi.mocked(getAuthStatus).mockReturnValue('authenticated')
    vi.mocked(initAuth).mockResolvedValue(kasir)
    vi.mocked(signOut).mockResolvedValue(undefined)

    render(<AppRouter />)
    await waitFor(() => expect(screen.getByTestId('cashier-dashboard')).toBeInTheDocument())

    fireEvent.click(screen.getByRole('button', { name: /Keluar/ }))
    // Confirmation dialog opens; signOut not yet called
    expect(signOut).not.toHaveBeenCalled()
    await waitFor(() => expect(screen.getByRole('dialog')).toBeInTheDocument())
    const dialog = screen.getByRole('dialog')
    fireEvent.click(within(dialog).getByRole('button', { name: /Keluar/ }))
    expect(signOut).toHaveBeenCalledTimes(1)

    act(() => {
      authListener?.(unauthenticated, 'unauthenticated')
    })

    await waitFor(() => expect(screen.getByLabelText(/Username/)).toBeInTheDocument())
    expect(screen.queryByRole('button', { name: /Keluar/ })).not.toBeInTheDocument()
  })
})
