// Unit-only optional projection. The F3 backend currently supplies only `user`.
import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, render, screen } from '@testing-library/react'
import { AppRouter } from '@/App'
import { authenticate, getAuthState, signOut, validateSession } from '@/auth/store'

afterEach(async () => { cleanup(); await signOut(); vi.unstubAllGlobals() })

describe('optional greeting projection', () => {
  for (const role of ['owner', 'kasir'] as const) {
    it(`prefers a projected display name without changing shift ownership (${role})`, async () => {
      const user = `unit.${role}`
      let display: unknown = 'nAma Tampil Uji'
      vi.stubGlobal('fetch', async (url: string) => {
        const result = (() => {
          switch (url) {
            case '/api/csrf-token': return { csrf_token: crypto.randomUUID() }
            case '/api/login': case '/api/session': return { user, role, display_name: display }
            case '/api/state': return { branch: 'PLAJU', role, active: { id: 42, user, slot: 'Pagi' }, stock: 136, history: [], shift_state: 'own', busy: false, active_shift_report: { count: 0, total: 0, tunai: 0, qr: 0, items: {}, recent_transactions: [] }, report: { count: 0, total: 0, tunai: 0, qr: 0, items: {}, recent_transactions: [] } }
            case '/api/report': return { report: { total: 0, count: 0, tunai: 0, qr: 0 } }
            case '/api/logout': return {}
            default: throw new Error(`Unexpected unit fixture route: ${url}`)
          }
        })()
        return new Response(JSON.stringify({ ok: true, ...result }), { status: 200 })
      })
      await authenticate(user, crypto.randomUUID())
      expect(getAuthState()).toMatchObject({ user, role, displayName: 'nAma Tampil Uji' })
      window.history.replaceState(null, '', role === 'owner' ? '/owner/dashboard' : '/dashboard')
      render(<AppRouter />)
      await screen.findByRole('heading', { name: 'Selamat datang, nAma Tampil Uji!' })
      await screen.findByRole('heading', { name: role === 'owner' ? 'Shift Aktif (Milik Owner)' : 'Shift Pagi' })
      display = 'nAma Dari Sesi'
      await act(async () => { await validateSession() })
      await screen.findByRole('heading', { name: 'Selamat datang, nAma Dari Sesi!' })
      for (display of ['   ', undefined, 7]) {
        await act(async () => { await validateSession() })
        await screen.findByRole('heading', { name: `Selamat datang, ${user}!` })
      }
    })
  }
})
