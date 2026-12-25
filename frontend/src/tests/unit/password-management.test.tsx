import AppRouter from '@/App'
import { getAuthState, validateSession } from '@/auth/store'
import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { AppShell } from '@/components/layout/AppShell'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const change = 'Ganti Kata Sandi'
const current = 'Kata sandi saat ini'
const next = 'Kata sandi baru'
const confirm = 'Konfirmasi kata sandi baru'
const button = (name: string) => screen.getByRole('button', { name })

function shell(role: 'owner' | 'kasir' = 'kasir') {
  render(<MemoryRouter><AppShell role={role} userName="Rani" branch="Plaju" onLogout={vi.fn()} /></MemoryRouter>)
}

it.each(['owner', 'kasir'] as const)('opens from both %s identities and discards canceled input', role => {
  shell(role)
  expect(button(change)).toHaveTextContent('Rani')
  fireEvent.click(button(change))
  const field = screen.getByLabelText(current)
  expect(field).toHaveAttribute('type', 'password')
  fireEvent.change(field, { target: { value: 'contoh-lama-1' } })
  fireEvent.click(button('Tampilkan kata sandi saat ini'))
  expect(field).toHaveAttribute('type', 'text')
  fireEvent.click(button('Sembunyikan kata sandi saat ini'))
  expect(field).toHaveAttribute('type', 'password')
  fireEvent.click(button('Batal'))
  fireEvent.click(button('Buka menu'))
  const drawer = screen.getByRole('dialog', { name: 'Menu navigasi' })
  const identity = within(drawer).getByRole('button', { name: change })
  expect(identity).toHaveTextContent('Rani')
  fireEvent.click(identity)
  expect(drawer).not.toBeInTheDocument()
  expect(screen.getByRole('dialog', { name: change })).toBeVisible()
  for (const label of [current, next, confirm]) expect(screen.getByLabelText(label)).toHaveValue('')
})

const oldPassword = 'contoh-lama-1'
const newPassword = 'a'.repeat(12)
function submit(value = newPassword, repeat = value, label = current, previous = oldPassword) {
  for (const [name, text] of [[label, previous], [next, value], [confirm, repeat]]) {
    fireEvent.change(screen.getByLabelText(name), { target: { value: text } })
  }
  fireEvent.click(button('Simpan Perubahan'))
}

it('rejects invalid values without sending secrets', () => {
  const fetch = vi.fn(async (url: string) => {
    if (String(url).endsWith('/api/state')) {
      return Response.json({ ok: true, shift_state: 'none', active: null, busy: false, branch: 'PLAJU', role: 'kasir', stock: 0, history: [], active_shift_report: null, report: { count: 0, total: 0, tunai: 0, qr: 0, items: {}, recent_transactions: [] } })
    }
    if (String(url).includes('/api/password')) {
      return Response.json({ error: 'password endpoint must not be called' }, { status: 500 })
    }
    return Response.json({})
  })
  vi.stubGlobal('fetch', fetch)
  shell()
  fireEvent.click(button(change))
  submit(newPassword, newPassword, current, ' ')
  expect(screen.getByRole('alert')).toHaveTextContent('wajib')
  for (const value of [' '.repeat(12), 'a'.repeat(11), 'a'.repeat(129)]) {
    submit(value)
    expect(screen.getByRole('alert')).toHaveTextContent('12–128')
  }
  submit(oldPassword)
  expect(screen.getByRole('alert')).toHaveTextContent('berbeda')
  submit(newPassword, 'lain')
  expect(screen.getByRole('alert')).toHaveTextContent('tidak cocok')
  // F-02: the app shell also reads /api/state for the shift badge; only
  // password endpoints count as secret submissions.
  expect(fetch.mock.calls.filter(([url]) => String(url).includes('/api/password'))).toHaveLength(0)
})

async function accounts(status = 200) {
  const mutation = vi.fn<(path: string, init: RequestInit) => void>()
  vi.stubGlobal('fetch', async (path: string, init: RequestInit) => {
    if (path.endsWith('/session')) return Response.json({
      ok: true, user: 'rani', role: 'owner', csrf_token: 'csrf-test', session_guard: 'guard-test',
    })
    if (path.endsWith('/cashier')) return Response.json({ ok: true, cashiers: [
      { user: 'rani', role: 'owner', is_active: 1 },
      { user: 'budi', role: 'kasir', is_active: 1 },
    ] })
    // F-02: the shell's shift badge reads /api/state; keep it out of the
    // password mutation count.
    if (path.endsWith('/api/state')) {
      return Response.json({ ok: true, shift_state: 'none', active: null, busy: false, branch: 'PLAJU', role: 'owner', stock: 0, history: [], active_shift_report: null, report: { count: 0, total: 0, tunai: 0, qr: 0, items: {}, recent_transactions: [] } })
    }
    if (path.endsWith('/api/password-change') || path.endsWith('/api/password-reset')) {
      mutation(path, init)
      return Response.json(status === 200 ? { ok: true } : { error: oldPassword }, { status })
    }
    return Response.json({})
  })
  await validateSession()
  window.history.replaceState({}, '', '/owner/accounts')
  render(<AppRouter />)
  await screen.findByRole('row', { name: /budi/ })
  return mutation
}

it('changes via CSRF-bound POST and returns to login without a second logout', async () => {
  const mutation = await accounts()
  fireEvent.click(button(change))
  submit()
  await waitFor(() => expect(window.location.pathname).toBe('/login'))
  expect(getAuthState().authenticated).toBe(false)
  expect(mutation).toHaveBeenCalledTimes(1)
  const [path, init] = mutation.mock.calls[0]
  expect(path).toBe('/api/password-change')
  expect(init.method).toBe('POST')
  expect(new Headers(init.headers).get('X-CSRF-Token')).toBe('csrf-test')
  expect(JSON.parse(String(init.body))).toEqual({
    current_password: oldPassword, new_password: newPassword, confirm_password: newPassword,
  })
})

it.each([[400, /salah/], [403, /izin/], [429, /Terlalu banyak/]] as const)('handles %i without echoing server details', async (status, message) => {
  const mutation = await accounts(status)
  fireEvent.click(button(change))
  submit()
  const alert = await screen.findByRole('alert')
  expect(alert).toHaveTextContent(message)
  expect(alert).not.toHaveTextContent(oldPassword)
  expect(mutation).toHaveBeenCalledTimes(1)
  expect(getAuthState().authenticated).toBe(true)
})

it('resets only a Kasir and keeps the Owner signed in', async () => {
  const mutation = await accounts()
  const reset = 'Reset Kata Sandi'
  expect(within(screen.getByRole('row', { name: /rani/ })).queryByRole('button', { name: reset })).toBeNull()
  fireEvent.click(within(screen.getByRole('row', { name: /budi/ })).getByRole('button', { name: reset }))
  expect(screen.getByRole('dialog', { name: reset })).toHaveTextContent('budi')
  const value = 'b'.repeat(128)
  submit(value, value, 'Kata sandi Owner')
  await screen.findByText(/Kata sandi budi berhasil direset/)
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(getAuthState()).toMatchObject({ authenticated: true, role: 'owner' })
  expect(window.location.pathname).toBe('/owner/accounts')
  expect(mutation).toHaveBeenCalledTimes(1)
  const [path, init] = mutation.mock.calls[0]
  expect(path).toBe('/api/password-reset')
  expect(init.method).toBe('POST')
  expect(new Headers(init.headers).get('X-CSRF-Token')).toBe('csrf-test')
  expect(JSON.parse(String(init.body))).toEqual({
    target_user: 'budi', current_password: oldPassword, new_password: value, confirm_password: value,
  })
})
