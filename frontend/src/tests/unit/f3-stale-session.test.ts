import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import { once } from 'node:events'
import { createHash } from 'node:crypto'
import { spawn } from 'node:child_process'
import { createInterface } from 'node:readline'
import path from 'node:path'
import process from 'node:process'

const ROOT = process.cwd()
const CONTROL = path.join(ROOT, 'e2e-tools/backend.py')

/** Minimal cookie-jar HTTP client against the isolated test backend. */
function makeClient(base: string) {
  const jar = new Map<string, string>()
  async function request(method: 'GET' | 'POST', apiPath: string, body?: unknown, options: { csrf?: string; cookie?: string } = {}) {
    const headers: Record<string, string> = { Origin: 'http://localhost:5174' }
    if (body !== undefined) headers['Content-Type'] = 'application/json'
    if (options.csrf) headers['X-CSRF-Token'] = options.csrf
    if (options.cookie) headers.Cookie = options.cookie
    const response = await fetch(`${base}/api/${apiPath}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      redirect: 'error',
    })
    for (const part of response.headers.getSetCookie?.() ?? []) {
      const [pair] = part.split(';')
      const index = pair.indexOf('=')
      if (index < 0) continue
      const name = pair.slice(0, index).trim()
      const value = pair.slice(index + 1).trim()
      if (value === '') jar.delete(name)
      else jar.set(name, value)
    }
    return { status: response.status, body: await response.json().catch(() => null) }
  }
  const cookieHeader = () => Array.from(jar.entries()).map(([k, v]) => `${k}=${v}`).join('; ')
  const anonCsrf = async () => {
    const response = await request('GET', 'csrf-token')
    expect(response.status).toBe(200)
    expect(response.body.preauth).toBe(true)
    return response.body.csrf_token as string
  }
  const login = async (user: string, password: string, cookie?: string) => {
    const csrfResponse = await request('GET', 'csrf-token', undefined, { cookie: cookie ?? cookieHeader() })
    const csrf = (csrfResponse.body?.csrf_token ?? (await anonCsrf())) as string
    // If the server re-bootstrapped (stale session), the fresh pre-auth token
    // and cookie are authoritative for the login attempt.
    const effectiveCookie = csrfResponse.body?.stale_session ? cookieHeader() : (cookie ?? cookieHeader())
    return request('POST', 'login', { user, password }, { csrf, cookie: effectiveCookie })
  }
  const session = (cookie?: string) => request('GET', 'session', undefined, { cookie: cookie ?? cookieHeader() })
  const csrfWith = (cookie?: string) => request('GET', 'csrf-token', undefined, { cookie: cookie ?? cookieHeader() })
  return { request, login, session, csrfWith, jar }
}

describe('F3-UAT-05 stale session login bootstrap', () => {
  let child: ReturnType<typeof spawn>
    let lines: AsyncIterator<string>
    let base: string
    let creds: { owner: string; kasir: string }

  const next = async () => JSON.parse((await lines.next()).value)
  const control = async (op: string, arg?: unknown) => {
    child.stdin.write(JSON.stringify([op, arg]) + '\n')
    return next()
  }

  beforeAll(async () => {
    const PYTHON = process.env.PYTHON || 'python3'
    child = spawn(PYTHON, ['-u', CONTROL], {
      cwd: ROOT,
      stdio: ['pipe', 'pipe', 'inherit'],
      env: { ...process.env, CIHUY_DEV_MODE: 'true', CIHUY_TEST_MODE: 'true', CILHUY_ALLOWED_ORIGINS: 'http://localhost:5174,http://127.0.0.1:5174', CIHUY_ALLOWED_ORIGINS: 'http://localhost:5174,http://127.0.0.1:5174' },
    })
    lines = createInterface({ input: child.stdout })[Symbol.asyncIterator]()
    const port = (await next()) as number
        base = `http://127.0.0.1:${port}`
        await control('seed', { shift: 'none', users: { owner: 'e2e.owner', kasir: 'e2e.kasir' } })
        creds = (await control('fixture-password')) as { owner: string; kasir: string }
  }, 30_000)

  afterAll(async () => {
    try { await control('down') } catch { /* already down */ }
    child.stdin.end()
    await once(child, 'close')
  })

  const digestOf = (cookie: string) => createHash('sha256').update(cookie).digest('hex')

  it('expired session returns bootstrap_stale, then login succeeds with a rotated cookie', async () => {
    const client = makeClient(base)
    const first = await client.login('e2e.kasir', creds.kasir); if (first.status !== 200) throw new Error('FIRST_LOGIN '+JSON.stringify(first.body)); expect(first.status).toBe(200)
    const session = client.jar.get('session_token')!
    expect(session).toBeTruthy()
    await control('expire', digestOf(session))

    const staleSession = await client.session(`session_token=${session}`)
    expect(staleSession.status).toBe(401)
    expect(staleSession.body.code).toBe('bootstrap_stale')

    const staleCsrf = await client.csrfWith(`session_token=${session}`)
    expect(staleCsrf.status).toBe(200)
    expect(staleCsrf.body.preauth).toBe(true)
    expect(staleCsrf.body.stale_session).toBe(true)

    const loginResponse = await client.login('e2e.kasir', creds.kasir, `session_token=${session}`)
    expect(loginResponse.status, JSON.stringify(loginResponse.body)).toBe(200)
    expect(client.jar.get('session_token')).toBeTruthy()
    expect(client.jar.get('session_token')).not.toBe(session)
  })

  it('revoked session also re-bootstraps anonymously and rotates the session', async () => {
    const client = makeClient(base)
    const first = await client.login('e2e.owner', creds.owner); if (first.status !== 200) throw new Error('FIRST_LOGIN '+JSON.stringify(first.body)); expect(first.status).toBe(200)
    const session = client.jar.get('session_token')!
    await control('revoke', digestOf(session))

    const staleCsrf = await client.csrfWith(`session_token=${session}`)
    expect(staleCsrf.status).toBe(200)
    expect(staleCsrf.body.stale_session).toBe(true)
    const loginResponse = await client.login('e2e.owner', creds.owner, `session_token=${session}`)
    expect(loginResponse.status).toBe(200)
    expect(client.jar.get('session_token')).not.toBe(session)
  })

  it('unknown and cross-database session cookies are stale and bootstrap anonymously', async () => {
    const client = makeClient(base)
    const unknown = 'not-a-real-session-token'
    const staleCsrf = await client.csrfWith(`session_token=${unknown}`)
    expect(staleCsrf.status).toBe(200)
    expect(staleCsrf.body.stale_session).toBe(true)
    const staleLogin = await client.login('e2e.kasir', creds.kasir, `session_token=${unknown}`); expect(staleLogin.status, JSON.stringify(staleLogin.body)).toBe(200)

    // A valid-format token from another database is unknown here.
    const otherDbCookie = 'c29tZXRoaW5nLXNlc3Npb24tdG9rZW4tY3Jvc3MtZGFibGU='
    const cross = await client.csrfWith(`session_token=${otherDbCookie}`)
    expect(cross.status).toBe(200)
    expect(cross.body.stale_session).toBe(true)
    const crossLogin = await client.login('e2e.kasir', creds.kasir, `session_token=${otherDbCookie}`); expect(crossLogin.status, JSON.stringify(crossLogin.body)).toBe(200)
  })
})
