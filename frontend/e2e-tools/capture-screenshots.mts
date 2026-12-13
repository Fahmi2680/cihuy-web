// F2 FIX10 — Visual Evidence: 24 screenshots (6 screens × 4 viewports)
// Starts backend.server directly with fixture DBs, then Vite, then Playwright.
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
  // Find a free port using a temp server
  const { Server } = await import('node:http')
  const testServer = new Server()
  await new Promise<void>((resolve) => testServer.listen(0, '127.0.0.1', resolve))
  const port = (testServer.address() as any).port
  testServer.close()

  const child = spawn(process.env.PYTHON || 'python', [
    '-c',
    `import sys, os, threading
sys.path.insert(0, r'${repoRoot.replace(/\\/g, '/')}')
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

async function startVite() {
  const { createServer } = await import('vite')
  const vite = await createServer({
    root: frontend,
    logLevel: 'warn',
    server: {
      host: '127.0.0.1',
      port: VITE_PORT,
      strictPort: true,
      hmr: false,
    },
  })
  await vite.listen()
  return vite
}

async function stopVite(vite: any) {
  await vite.close()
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
          // SPA fallback: serve index.html for any non-asset route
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
  // Build frontend once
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

    if (scenario.role !== 'none') {
      backendPort = await startBackend(scenario.fixtureDb)
      console.log(`Backend started for ${scenario.label} on port ${backendPort}`)
    }

    const server = startStaticServer(backendPort)
    await new Promise<void>((resolve) => server.listen(VITE_PORT, '127.0.0.1', resolve))

    const page = await context.newPage()

    for (const vp of VIEWPORTS) {
      await page.setViewportSize({ width: vp.width, height: vp.height })

      if (scenario.role !== 'none') {
        await page.goto(`http://localhost:${VITE_PORT}/login`, { waitUntil: 'networkidle' })
        await page.waitForTimeout(2000)
        // Debug screenshot of login page
        await page.screenshot({ path: path.join(SCREENSHOT_DIR, `debug-login-${scenario.name}-${vp.name}.png`), fullPage: true })
        try {
          await page.getByRole('textbox', { name: /username/i }).fill(scenario.user, { timeout: 5000 })
          await page.getByLabel(/^kata sandi/i).fill(scenario.password, { timeout: 5000 })
          await page.getByRole('button', { name: /^masuk$/i }).click()
          await page.waitForURL(new RegExp(scenario.route + '$'), { timeout: 10000 })
        } catch (e) {
          console.log(`Login failed for ${scenario.label} at ${vp.name}: ${e.message}`)
          await page.screenshot({ path: path.join(SCREENSHOT_DIR, `debug-login-fail-${scenario.name}-${vp.name}.png`), fullPage: true })
        }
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
