import { beforeEach, describe, expect, it, vi } from 'vitest'
import type { ClassifiedApiError } from '@/types/index'

type ClientModule = typeof import('@/api/client')
type Call = {
  url: string
  method: string
  token?: string
  guard?: string
  body?: unknown
}

const ORIGIN = 'http://localhost:5173'

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function deferred<T>() {
  let resolve!: (value: T) => void
  let reject!: (reason?: unknown) => void
  const promise = new Promise<T>((res, rej) => { resolve = res; reject = rej })
  return { promise, resolve, reject }
}

async function rejectionOf(promise: Promise<unknown>): Promise<ClassifiedApiError> {
  try {
    await promise
  } catch (error) {
    return error as ClassifiedApiError
  }
  throw new Error('promise seharusnya menolak')
}

describe('R05 klasifikasi CSRF client', () => {
  let client: ClientModule
  let calls: Call[]

  beforeEach(async () => {
    vi.resetModules()
    vi.unstubAllGlobals()
    calls = []
    client = await import('@/api/client')
  })

  function install(handler: (call: Call) => Response | Promise<Response>) {
    vi.stubGlobal('fetch', async (input: string | URL | Request, init?: RequestInit) => {
      const headers = (init?.headers ?? {}) as Record<string, string>
      const call: Call = {
        url: String(input),
        method: init?.method ?? 'GET',
        token: headers['X-CSRF-Token'],
        guard: headers['X-Session-Guard'],
        body: typeof init?.body === 'string' ? JSON.parse(init.body) : undefined,
      }
      calls.push(call)
      return handler(call)
    })
  }

  const count = (url: string, method?: string) =>
    calls.filter((call) => call.url === url && (method === undefined || call.method === method)).length

  function seedOldBinding() {
    install((call) => {
      if (call.url === '/api/csrf-token') {
        return json({ ok: true, csrf_token: 'token-lama', session_guard: 'guard-lama', expires_in: 600 })
      }
      throw new Error(`route fixture tak terduga: ${call.method} ${call.url}`)
    })
  }

  it('mengklasifikasikan code eksplisit tanpa menebak dari pesan generik', () => {
    expect(client.classifyApiError(403, { code: 'csrf_failed', error: 'CSRF token tidak valid' })).toMatchObject({
      type: 'CSRF_FAILED', status: 403, retryable: true,
    })
    expect(client.classifyApiError(403, { code: 'forbidden', error: 'Akses ditolak' })).toMatchObject({
      type: 'FORBIDDEN', status: 403, retryable: false,
    })
    expect(client.classifyApiError(403, { code: 'invalid_origin', error: 'Origin tidak diizinkan' })).toMatchObject({
      type: 'INVALID_ORIGIN', status: 403, retryable: false,
    })
    expect(client.classifyApiError(403, { code: 'session_changed', error: 'Sesi berubah' })).toMatchObject({
      type: 'SESSION_CHANGED', status: 403, retryable: false,
    })
    expect(client.classifyApiError(403, { error: 'CSRF token tidak valid' })).toMatchObject({
      type: 'FORBIDDEN', status: 403, retryable: false,
    })
    expect(client.classifyApiError(403, { error: 'Akses ditolak' }).type).toBe('FORBIDDEN')
  })

  it('me-refresh binding yang sama lalu me-retry tepat sekali untuk csrf_failed pra-mutasi', async () => {
    let csrfCalls = 0
    let targetCalls = 0
    install((call) => {
      if (call.url === '/api/csrf-token') {
        csrfCalls += 1
        return json({
          ok: true,
          csrf_token: csrfCalls === 1 ? 'token-lama' : 'token-baru',
          session_guard: 'guard-sama',
          expires_in: 600,
        })
      }
      if (call.url === '/api/state' && call.method === 'POST') {
        targetCalls += 1
        if (targetCalls === 1) {
          return json({ ok: false, code: 'csrf_failed', retryable: true, error: 'CSRF token tidak valid' }, 403)
        }
        return json({ ok: true, marker: 'berhasil' })
      }
      throw new Error(`route fixture tak terduga: ${call.method} ${call.url}`)
    })

    await expect(client.apiPost('/state', {})).resolves.toMatchObject({ marker: 'berhasil' })
    expect(csrfCalls).toBe(2)
    expect(targetCalls).toBe(2)
    expect(calls.filter((call) => call.url === '/api/state')[0]).toMatchObject({ token: 'token-lama', guard: 'guard-sama' })
    expect(calls.filter((call) => call.url === '/api/state')[1]).toMatchObject({ token: 'token-baru', guard: 'guard-sama' })
    expect(calls.filter((call) => call.url === '/api/csrf-token')[1]?.guard).toBe('guard-sama')
  })

  it.each([
    ['RBAC forbidden', 403, { ok: false, code: 'forbidden', retryable: false, error: 'Akses ditolak' }, 'FORBIDDEN'],
    ['origin invalid', 403, { ok: false, code: 'invalid_origin', retryable: false, error: 'Origin tidak diizinkan' }, 'INVALID_ORIGIN'],
    ['403 generik tanpa code', 403, { ok: false, error: 'Akses ditolak' }, 'FORBIDDEN'],
    ['403 pesan CSRF tanpa code eksplisit', 403, { ok: false, error: 'CSRF token tidak valid' }, 'FORBIDDEN'],
    ['session_changed', 403, { ok: false, code: 'session_changed', retryable: false, error: 'Sesi berubah' }, 'SESSION_CHANGED'],
    ['rate limited', 429, { ok: false, error: 'Terlalu banyak percobaan' }, 'RATE_LIMITED'],
    ['backend unavailable ambigu', 500, { ok: false, error: 'Error internal' }, 'BACKEND_UNAVAILABLE'],
    ['konflik bisnis', 409, { ok: false, error: 'Konflik' }, 'UNKNOWN'],
    ['respons sukses malformed', 200, { marker: 'tanpa ok' }, 'UNKNOWN'],
  ])('tidak me-retry mutasi untuk %s', async (_name, status, body, expectedType) => {
    install((call) => {
      if (call.url === '/api/csrf-token') {
        return json({ ok: true, csrf_token: 'token-lama', session_guard: 'guard-lama', expires_in: 600 })
      }
      if (call.url === '/api/state') return json(body, status)
      throw new Error(`route fixture tak terduga: ${call.method} ${call.url}`)
    })

    const error = await rejectionOf(client.apiPost('/state', {}))
    expect(error.type).toBe(expectedType)
    expect(count('/api/state', 'POST')).toBe(1)
    expect(count('/api/csrf-token', 'GET')).toBe(1)
  })

  it('401 pada apiPost tidak di-retry, mengembalikan null, dan membersihkan generation binding', async () => {
    install((call) => {
      if (call.url === '/api/csrf-token') {
        return json({ ok: true, csrf_token: 'token-lama', session_guard: 'guard-lama', expires_in: 600 })
      }
      if (call.url === '/api/state') return json({ ok: false, error: 'Sesi tidak berlaku' }, 401)
      throw new Error(`route fixture tak terduga: ${call.method} ${call.url}`)
    })

    await expect(client.apiPost('/state', {})).resolves.toBeNull()
    expect(count('/api/state', 'POST')).toBe(1)
    expect(count('/api/csrf-token', 'GET')).toBe(1)

    calls.length = 0
    install((call) => {
      if (call.url === '/api/csrf-token') {
        return json({ ok: true, csrf_token: 'token-fresh', session_guard: 'guard-fresh', expires_in: 600 })
      }
      if (call.url === '/api/state') return json({ ok: true, marker: 'ok' })
      throw new Error(`route fixture tak terduga: ${call.url}`)
    })
    await expect(client.apiPost('/state', {})).resolves.toMatchObject({ marker: 'ok' })
    expect(count('/api/csrf-token', 'GET')).toBe(1)
  })

  it('tidak me-retry kegagalan jaringan dan tidak menyamarkannya sebagai retry CSRF', async () => {
    install((call) => {
      if (call.url === '/api/csrf-token') {
        return json({ ok: true, csrf_token: 'token-lama', session_guard: 'guard-lama', expires_in: 600 })
      }
      if (call.url === '/api/state') throw new TypeError('network fixture')
      throw new Error(`route fixture tak terduga: ${call.method} ${call.url}`)
    })

    const error = await rejectionOf(client.apiPost('/state', {}))
    expect(error.type).toBe('BACKEND_UNAVAILABLE')
    expect(count('/api/state', 'POST')).toBe(1)
    expect(count('/api/csrf-token', 'GET')).toBe(1)
  })

  it('tidak me-retry bila refresh mengembalikan token yang sama', async () => {
    let csrfCalls = 0
    install((call) => {
      if (call.url === '/api/csrf-token') {
        csrfCalls += 1
        return json({ ok: true, csrf_token: 'token-lama', session_guard: 'guard-sama', expires_in: 600 })
      }
      if (call.url === '/api/state') {
        return json({ ok: false, code: 'csrf_failed', retryable: true, error: 'CSRF token tidak valid' }, 403)
      }
      throw new Error(`route fixture tak terduga: ${call.method} ${call.url}`)
    })

    const error = await rejectionOf(client.apiPost('/state', {}))
    expect(error.type).toBe('CSRF_FAILED')
    expect(csrfCalls).toBe(2)
    expect(count('/api/state', 'POST')).toBe(1)
  })

  it('tidak me-retry bila guard refresh berubah (rotasi sesi user sama/tab lain)', async () => {
    let csrfCalls = 0
    install((call) => {
      if (call.url === '/api/csrf-token') {
        csrfCalls += 1
        return json({
          ok: true,
          csrf_token: csrfCalls === 1 ? 'token-lama' : 'token-sesi-baru',
          session_guard: csrfCalls === 1 ? 'guard-lama' : 'guard-baru',
          expires_in: 600,
        })
      }
      if (call.url === '/api/state') {
        return json({ ok: false, code: 'csrf_failed', retryable: true, error: 'CSRF token tidak valid' }, 403)
      }
      throw new Error(`route fixture tak terduga: ${call.method} ${call.url}`)
    })

    const error = await rejectionOf(client.apiPost('/state', {}))
    expect(error.type).toBe('CSRF_FAILED')
    expect(csrfCalls).toBe(2)
    expect(count('/api/state', 'POST')).toBe(1)
  })

  it('tidak me-retry dan meneruskan session_changed dari refresh', async () => {
    let csrfCalls = 0
    install((call) => {
      if (call.url === '/api/csrf-token') {
        csrfCalls += 1
        if (csrfCalls === 1) {
          return json({ ok: true, csrf_token: 'token-lama', session_guard: 'guard-lama', expires_in: 600 })
        }
        return json({ ok: false, code: 'session_changed', retryable: false, error: 'Sesi berubah' }, 403)
      }
      if (call.url === '/api/state') {
        return json({ ok: false, code: 'csrf_failed', retryable: true, error: 'CSRF token tidak valid' }, 403)
      }
      throw new Error(`route fixture tak terduga: ${call.method} ${call.url}`)
    })

    const error = await rejectionOf(client.apiPost('/state', {}))
    expect(error.type).toBe('SESSION_CHANGED')
    expect(count('/api/state', 'POST')).toBe(1)
    expect(count('/api/csrf-token', 'GET')).toBe(2)
  })

  it('tidak me-retry bila refresh gagal jaringan; error CSRF asli dipertahankan', async () => {
    let csrfCalls = 0
    install((call) => {
      if (call.url === '/api/csrf-token') {
        csrfCalls += 1
        if (csrfCalls === 1) {
          return json({ ok: true, csrf_token: 'token-lama', session_guard: 'guard-lama', expires_in: 600 })
        }
        throw new TypeError('network fixture saat refresh')
      }
      if (call.url === '/api/state') {
        return json({ ok: false, code: 'csrf_failed', retryable: true, error: 'CSRF token tidak valid' }, 403)
      }
      throw new Error(`route fixture tak terduga: ${call.method} ${call.url}`)
    })

    const error = await rejectionOf(client.apiPost('/state', {}))
    expect(error.type).toBe('CSRF_FAILED')
    expect(count('/api/state', 'POST')).toBe(1)
    expect(csrfCalls).toBe(2)
  })

  it('standalone auth generation guard membuang hasil refresh lama setelah clearAuthState', async () => {
    seedOldBinding()
    await client.refreshSessionCsrfToken()

    const pendingRefresh = deferred<Response>()
    let targetCalls = 0
    install((call) => {
      if (call.url === '/api/csrf-token') return pendingRefresh.promise
      if (call.url === '/api/state') {
        targetCalls += 1
        return json({ ok: false, code: 'csrf_failed', retryable: true, error: 'CSRF token tidak valid' }, 403)
      }
      throw new Error(`route fixture tak terduga: ${call.method} ${call.url}`)
    })

    const pending = rejectionOf(client.apiPost('/state', {}))
    await vi.waitFor(() => expect(targetCalls).toBe(1))
    client.clearAuthState()
    pendingRefresh.resolve(json({ ok: true, csrf_token: 'token-lama', session_guard: 'guard-lama', expires_in: 600 }))
    const error = await pending
    expect(error.type).toBe('CSRF_FAILED')
    expect(targetCalls).toBe(1)
  })

  it('binding dari /session dipakai post berikutnya tanpa fetch token tambahan', async () => {
    install((call) => {
      if (call.url === '/api/session') {
        return json({
          ok: true, user: 'kasir.fixture', role: 'kasir', authenticated: true,
          csrf_token: 'token-sesi', session_guard: 'guard-sesi',
        })
      }
      if (call.url === '/api/state') return json({ ok: true, marker: 'ok' })
      throw new Error(`route fixture tak terduga: ${call.method} ${call.url}`)
    })

    await expect(client.getSession()).resolves.toMatchObject({ session_guard: 'guard-sesi' })
    await expect(client.apiPost('/state', {})).resolves.toMatchObject({ marker: 'ok' })
    expect(count('/api/csrf-token', 'GET')).toBe(0)
    expect(count('/api/state', 'POST')).toBe(1)
    expect(calls.find((call) => call.url === '/api/state')).toMatchObject({ token: 'token-sesi', guard: 'guard-sesi' })
  })

  it('generation guard juga membuang binding /session yang selesai setelah clearAuthState', async () => {
    const pendingSession = deferred<Response>()
    let csrfCalls = 0
    install((call) => {
      if (call.url === '/api/session') return pendingSession.promise
      if (call.url === '/api/csrf-token') {
        csrfCalls += 1
        return json({ ok: true, csrf_token: 'token-fresh', session_guard: 'guard-fresh', expires_in: 600 })
      }
      if (call.url === '/api/state') return json({ ok: true, marker: 'ok' })
      throw new Error(`route fixture tak terduga: ${call.method} ${call.url}`)
    })

    const pending = client.getSession()
    client.clearAuthState()
    pendingSession.resolve(json({
      ok: true, user: 'kasir.fixture', role: 'kasir', authenticated: true,
      csrf_token: 'token-usang', session_guard: 'guard-usang',
    }))
    await pending
    await expect(client.apiPost('/state', {})).resolves.toMatchObject({ marker: 'ok' })
    expect(csrfCalls).toBe(1)
    expect(calls.find((call) => call.url === '/api/state')).toMatchObject({ token: 'token-fresh', guard: 'guard-fresh' })
  })

  it('login sukses menaikkan generation dan membersihkan binding sesi lama', async () => {
    seedOldBinding()
    await client.refreshSessionCsrfToken()

    install((call) => {
      if (call.url === '/api/csrf-token') {
        return json({ ok: true, csrf_token: 'token-baru', session_guard: 'guard-baru', expires_in: 600 })
      }
      if (call.url === '/api/login') return json({ ok: true, user: 'owner.fixture', role: 'owner' })
      if (call.url === '/api/state') return json({ ok: true, marker: 'ok' })
      throw new Error(`route fixture tak terduga: ${call.method} ${call.url}`)
    })

    await expect(client.login('owner.fixture', 'synthetic-password')).resolves.toMatchObject({ role: 'owner' })
    calls.length = 0
    await expect(client.apiPost('/state', {})).resolves.toMatchObject({ marker: 'ok' })
    expect(count('/api/csrf-token', 'GET')).toBe(1)
    expect(calls.find((call) => call.url === '/api/state')).toMatchObject({ token: 'token-baru', guard: 'guard-baru' })
  })

  it('login CSRF gagal tidak di-retry walau code csrf_failed', async () => {
    install((call) => {
      if (call.url === '/api/csrf-token') return json({ ok: true, csrf_token: 'preauth-token', preauth: true })
      if (call.url === '/api/login') {
        return json({ ok: false, code: 'csrf_failed', retryable: true, error: 'CSRF token pre-otentikasi diperlukan' }, 403)
      }
      throw new Error(`route fixture tak terduga: ${call.method} ${call.url}`)
    })

    const error = await rejectionOf(client.login('owner.fixture', 'synthetic-password'))
    expect(error.type).toBe('CSRF_FAILED')
    expect(count('/api/login', 'POST')).toBe(1)
    expect(count('/api/csrf-token', 'GET')).toBe(1)
  })

  it('logout sukses membersihkan binding; kegagalan jaringan tidak membersihkannya', async () => {
    seedOldBinding()
    await client.refreshSessionCsrfToken()
    install((call) => {
      if (call.url === '/api/logout') throw new TypeError('network fixture saat logout')
      if (call.url === '/api/state') return json({ ok: true, marker: 'tetap' })
      throw new Error(`route fixture tak terduga: ${call.method} ${call.url}`)
    })
    const failed = await rejectionOf(client.logout())
    expect(failed.type).toBe('BACKEND_UNAVAILABLE')
    calls.length = 0
    await expect(client.apiPost('/state', {})).resolves.toMatchObject({ marker: 'tetap' })
    expect(count('/api/csrf-token', 'GET')).toBe(0)
    expect(calls.find((call) => call.url === '/api/state')).toMatchObject({ token: 'token-lama', guard: 'guard-lama' })

    install((call) => {
      if (call.url === '/api/csrf-token') {
        return json({ ok: true, csrf_token: 'token-baru', session_guard: 'guard-baru', expires_in: 600 })
      }
      if (call.url === '/api/logout') return json({ ok: true })
      if (call.url === '/api/state') return json({ ok: true, marker: 'baru' })
      throw new Error(`route fixture tak terduga: ${call.method} ${call.url}`)
    })
    await expect(client.logout()).resolves.toMatchObject({ ok: true })
    calls.length = 0
    await expect(client.apiPost('/state', {})).resolves.toMatchObject({ marker: 'baru' })
    expect(count('/api/csrf-token', 'GET')).toBe(1)
    expect(calls.find((call) => call.url === '/api/state')).toMatchObject({ token: 'token-baru', guard: 'guard-baru' })
  })

  it('hanya memakai origin fixture pada handler lokal', () => {
    expect(ORIGIN).toContain('localhost')
  })

  it('login dengan sesi stale bootstrap_stale merebootstrap anonim sekali dan tidak mengubah payload', async () => {
    const attempts: Array<{ csrf: string | undefined; guard: string | undefined; body: unknown }> = []
    install((call) => {
      if (call.url === '/api/csrf-token') {
        if (call.token === undefined && !call.guard) {
          return json({ ok: true, csrf_token: 'preauth-anonim', preauth: true, stale_session: true })
        }
        return json({ ok: true, csrf_token: 'token-sesi', session_guard: 'guard-sesi', expires_in: 600 })
      }
      if (call.url === '/api/login') {
        attempts.push({ csrf: call.token, guard: call.guard, body: call.body })
        if (attempts.length === 1) {
          return json({ ok: false, code: 'bootstrap_stale', retryable: false, error: 'Sesi tidak berlaku' }, 401)
        }
        return json({ ok: true, user: 'kasir.fixture', role: 'kasir' })
      }
      throw new Error(`route fixture tak terduga: ${call.method} ${call.url}`)
    })

    await expect(client.login('kasir.fixture', 'synthetic-password')).resolves.toMatchObject({ user: 'kasir.fixture', role: 'kasir' })
    expect(attempts).toHaveLength(2)
    expect(attempts[0]).toMatchObject({ csrf: 'preauth-anonim', guard: undefined, body: { user: 'kasir.fixture', password: 'synthetic-password' } })
    expect(attempts[1]).toMatchObject({ csrf: 'preauth-anonim', guard: undefined, body: { user: 'kasir.fixture', password: 'synthetic-password' } })
    expect(count('/api/login', 'POST')).toBe(2)
  })

  it('login dengan bad credentials tetap satu percobaan tanpa merebootstrap', async () => {
    install((call) => {
      if (call.url === '/api/csrf-token') return json({ ok: true, csrf_token: 'preauth-anonim', preauth: true })
      if (call.url === '/api/login') return json({ ok: false, error: 'Nama akun atau kata sandi salah' }, 401)
      throw new Error(`route fixture tak terduga: ${call.method} ${call.url}`)
    })
    await expect(client.login('kasir.fixture', 'synthetic-password')).rejects.toMatchObject({ type: 'INVALID_CREDENTIALS' })
    expect(count('/api/login', 'POST')).toBe(1)
  })
})
