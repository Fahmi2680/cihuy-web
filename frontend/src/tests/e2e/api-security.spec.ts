// Protocol-level assertions only. These are not evidence of browser authentication.
import { test, expect, fixturePassword } from './support'

test('API security: invalid origin rejected despite valid preauth token', async ({ playwright, baseURL }) => {
  // Direct the API client to the IPv4 listener this fixture actually owns.
  const api = await playwright.request.newContext({ baseURL: baseURL!.replace('localhost', '127.0.0.1') })
  try {
    expect((await api.get('/api/session')).status()).toBe(401)
    const preauth = await api.get('/api/csrf-token')
    expect(preauth.status()).toBe(200)
    const { csrf_token } = await preauth.json()
    expect(csrf_token).toBeTruthy()
    const res = await api.post('/api/login', {
      headers: { Origin: 'https://invalid.example', 'X-CSRF-Token': csrf_token },
      data: { user: 'e2e.owner', password: fixturePassword('owner') },
    })
    expect(res.status()).toBe(403)
    expect((await res.json()).error).toMatch(/origin/i)
    expect((await api.get('/api/session')).status()).toBe(401)
  } finally { await api.dispose() }
})
