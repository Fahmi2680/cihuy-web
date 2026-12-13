// F2 FIX10 — Visual Evidence: 24 screenshots (6 screens × 4 viewports)
// Uses real backend login API to get session cookie, sets in Playwright context.
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { createInterface } from 'node:readline'
import { fileURLToPath } from 'node:url'
import path from 'node:path'
import fs from 'node:fs'
import http from 'node:http'
import { chromium } from 'playwright'

const frontend = fileURLToPath(new URL('../', import.meta.url))
const repoRoot = path.join(frontend, '..')
const VITE_PORT = 5173

const SCREENSHOT_DIR = path.join(frontend, 'test-results', 'f2-screenshots')
fs.mkdirSync(SCREENSHOT_DIR, { recursive: true })

type Scenario = {
  name: string
  label: string
  fixtureDb: string
  role: 'owner' | 'kasir' | 'none'
  route: string
  user: string
  password: string
}

const SCENARIOS: Scenario[] = [
  { name: 'login', label: 'Login', fixtureDb: 'no-shift', role: 'none', route: '/login', user: '', password: '' },
  { name: 'cashier-no-shift', label: 'Cashier — no active shift', fixtureDb: 'no-shift', role: 'kasir', route: '/dashboard', user: 'e2e.kasir', password: 'kasir_pass_test_fixture_2026' },
  { name: 'cashier-own-shift', label: 'Cashier — own active shift', fixtureDb: 'kasir-shift', role: 'kasir', route: '/dashboard', user: 'e2e.kasir', password: 'kasir_pass_test_fixture_2026' },
  { name: 'owner-no-shift', label: 'Owner — no active shift', fixtureDb: 'no-shift', role: 'owner', route: '/owner/dashboard', user: 'e2e.owner', password: 'owner_pass_test_fixture_2026' },
  { name: 'owner-own-shift', label: 'Owner — own active shift', fixtureDb: 'owner-shift', role: 'owner', route: '/owner/dashboard', user: 'e2e.owner', password: 'owner_pass_test_fixture_2026' },
  { name: 'other-operator-shift', label: 'Another operator owns active shift', fixtureDb: 'other-shift', role: 'kasir', route: '/dashboard', user: 'e2e.kasir', password: 'kasir_pass_test_fixture_2026' },
]

const VIEWPORTS = [
  { width: 1440, height: 900, name: 'desktop-1440' },
  { width: 768, height: 900, name: 'tablet-768' },
  { width: 390, height: 900, name: 'mobile-390' },
  { width: 320, height: 900, name: 'mobile-320' },
]

async function startBackend(dbFileName: string): Promise<number> {
  const dbPath = path.join(repoRoot, '.local/test', dbFileName)
  const { Server } = await import('node:http')
  const testServer = new Server()
  await new Promise<void>((resolve) => testServer.listen(0, '127.0.0.1', resolve))
  const port = (testServer.address() as any).port
  testServer.close()

  const child = spawn(process.env.PYTHON || 'python', [
    '-c',
    `import os, threading
from backend.server import server
http = server(${port}, r'${dbPath.replace(/\\/g, '/')}')
thread = threading.Thread(target=http.serve_forever, daemon=True)
thread.start()
print(${port}, flush=True)
http.serve_forever()`
  ], {
    cwd: frontend,
    stdio: ['pipe', 'pipe', 'inherit'],
    env: {
      ...process.env,
      CIHUY_DEV_MODE: 'true',
      CIHUY_TEST_MODE: 'true',
      CIHUY_DB_PATH: dbPath,
      PYTHONPATH: repoRoot.replace(/\\/g, '/'),
      CIHUY_ALLOWED_ORIGINS: `http://localhost:${VITE_PORT}`,
    },
  })
  const closed = once(child, 'close')
  const lines = createInterface({ input: child.stdout })[Symbol.asyncIterator]()

  async function reply() {
    const line = await lines.next()
    if (line.done) throw new Error('Fixture backend exited; inspect stderr.')
    return line.value.trim()
  }

  const actualPort = await reply()
  ;(globalThis as any).__backendChild = child
  ;(globalThis as any).__backendClosed = closed
  return parseInt(actualPort, 10)
}

async function stopBackend() {
  const child = (globalThis as any).__backendChild
  const closed = (globalThis as any).__backendClosed
  if (child) {
    child.stdin.end()
    try { await closed } catch {}
  }
}

async function loginViaApi(backendPort: number, user: string, password: string): Promise<string | null> {
  const csrfRes = await new Promise<{ status: number; headers: http.IncomingHttpHeaders; body: string }>((resolve, reject) => {
    const req = http.request({ hostname: '127.0.0.1', port: backendPort, path: '/api/csrf-token', method: 'GET', headers: { Origin: 'http://localhost:5173' } }, (res) => {
      let data = ''
      res.on('data', (c) => data += c)
      res.on('end', () => resolve({ status: res.statusCode!, headers: res.headers, body: data }))
    })
    req.on('error', reject)
    req.end()
  })

  const csrfSetCookie = csrfRes.headers['set-cookie']?.find((c: string) => c.startsWith('csrf_preauth='))
  if (!csrfSetCookie) return null
  const csrfToken = csrfSetCookie.split('=')[1]?.split(';')[0]
  if (!csrfToken) return null

  const loginRes = await new Promise<{ status: number; headers: http.IncomingHttpHeaders; body: string }>((resolve, reject) => {
    const body = JSON.stringify({ user, password })
    const req = http.request({
      hostname: '127.0.0.1',
      port: backendPort,
      path: '/api/login',
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Origin': 'http://localhost:5173',
        'Cookie': `csrf_preauth=${csrfToken}`,
        'X-CSRF-Token': csrfToken,
      },
    }, (res) => {
      let data = ''
      res.on('data', (c) => data += c)
      res.on('end', () => resolve({ status: res.statusCode!, headers: res.headers, body: data }))
    })
    req.on('error', reject)
    req.write(body)
    req.end()
  })

  if (loginRes.status !== 200) return null

  const sessionSetCookie = loginRes.headers['set-cookie']?.find((c: string) => c.startsWith('session_token='))
  if (!sessionSetCookie) return null
  return sessionSetCookie.split('=')[1]?.split(';')[0] ?? null
}

function startStaticServer(backendPort: number | null) {
  const distPath = path.join(frontend, 'dist')
  return http.createServer((req, res) => {
    const url = req.url!
    if (url.startsWith('/api') && backendPort) {
      const options: http.RequestOptions = {
        hostname: '127.0.0.1',
        port: backendPort,
        path: url,
        method: req.method,
        headers: req.headers,
      }
      const proxyReq = http.request(options, (proxyRes) => {
        res.writeHead(proxyRes.statusCode!, proxyRes.headers)
        proxyRes.pipe(res)
      })
      proxyReq.on('error', (e) => {
        res.writeHead(502)
        res.end(e.message)
      })
      if (req.method !== 'GET' && req.method !== 'HEAD') {
        req.pipe(proxyReq)
      } else {
        proxyReq.end()
      }
    } else {
      const filePath = path.join(distPath, url === '/' ? 'index.html' : url)
      fs.access(filePath, fs.constants.R_OK, (err) => {
        if (err) {
          const indexPath = path.join(distPath, 'index.html')
          res.writeHead(200)
          fs.createReadStream(indexPath).pipe(res)
          return
        }
        res.writeHead(200)
        fs.createReadStream(filePath).pipe(res)
      })
    }
  })
}

async function main() {
  console.log('Building frontend...')
  await new Promise<void>((resolve, reject) => {
    const build = spawn('cmd', ['/c', 'npm run build'], {
      cwd: frontend,
      stdio: ['pipe', 'pipe', 'inherit'],
      env: { ...process.env },
    })
    build.on('close', (code) => code === 0 ? resolve() : reject(new Error(`Build failed with code ${code}`)))
  })
  console.log('Build complete')

  const browser = await chromium.launch({ headless: true })
  const context = await browser.newContext()

  let totalSaved = 0

  for (const scenario of SCENARIOS) {
    let backendPort: number | null = null
    let sessionCookie: string | null = null

    if (scenario.role !== 'none') {
      backendPort = await startBackend(scenario.fixtureDb)
      console.log(`Backend started for ${scenario.label} on port ${backendPort}`)
      sessionCookie = await loginViaApi(backendPort, scenario.user, scenario.password)
      console.log(`Session obtained for ${scenario.label}: ${sessionCookie ? 'yes (' + sessionCookie.substring(0, 16) + '...)' : 'no'}`)
    }

    const server = startStaticServer(backendPort)
    await new Promise<void>((resolve) => server.listen(VITE_PORT, '127.0.0.1', resolve))

    const page = await context.newPage()

    for (const vp of VIEWPORTS) {
      await page.setViewportSize({ width: vp.width, height: vp.height })

      if (scenario.role !== 'none' && sessionCookie) {
        await context.addCookies([{
          name: 'session_token',
          value: sessionCookie,
          domain: 'localhost',
          path: '/',
          httpOnly: true,
          secure: false,
          sameSite: 'Lax',
        }])
        await page.goto(`http://localhost:${VITE_PORT}${scenario.route}`, { waitUntil: 'networkidle' })
      } else {
        await page.goto(`http://localhost:${VITE_PORT}${scenario.route}`, { waitUntil: 'networkidle' })
      }

      await page.waitForTimeout(3000)

      const fileName = `${scenario.name}-${vp.name}.png`
      const filePath = path.join(SCREENSHOT_DIR, fileName)
      await page.screenshot({ path: filePath, fullPage: true })
      console.log(`Screenshot saved: ${filePath}`)
      totalSaved++
    }

    await page.close()
    server.close()

    if (backendPort !== null) {
      await stopBackend()
      console.log(`Backend stopped for ${scenario.label}`)
    }
  }

  await context.close()
  await browser.close()

  console.log(`\nTotal screenshots saved: ${totalSaved}`)
  console.log(`Screenshot directory: ${SCREENSHOT_DIR}`)
}

main().catch((err) => {
  console.error(err)
  process.exit(1)
})
