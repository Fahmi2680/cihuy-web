import { defineConfig } from '@playwright/test'
const testPort = Number(process.env.CIHUY_E2E_PORT ?? 54173)
if (!Number.isInteger(testPort) || testPort < 49152 || testPort > 65535) {
  throw new Error('CIHUY_E2E_PORT harus port uji tersendiri antara 49152 dan 65535.')
}
// Spesifikasi p1-* adalah UAT live-only: butuh stack server nyata di 5173/5174
// dan kredensial FinalOwner/FinalKasir. Mereka tidak boleh ikut suite fixture
// terisolasi (port 54173) karena akan gagal ECONNREFUSED.
// Jalankan terpisah terhadap stack live:
//   npx playwright test -c playwright.p1-live.config.ts
// dengan BASE=http://127.0.0.1:5173 (5174 untuk p1-drawer-diag).
const p1LiveSpec = /p1-(closure|closure-checkpoint|closure-scroll|drawer-diag|enabled-iso|evidence)\.spec\.ts$/
export default defineConfig({
  testDir: './src/tests/e2e',
  // Default (full fixture suite) mengecualikan spesifikasi live P1.
  testIgnore: p1LiveSpec,
  workers: 1,
  fullyParallel: false,
  retries: 0,
  timeout: 60_000,
  expect: { timeout: 6000 },
  reporter: 'list',
  use: {
    browserName: 'chromium',
    baseURL: `http://localhost:${testPort}`,
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: 1,
    launchOptions: { args: ['--host-resolver-rules=MAP localhost 127.0.0.1'] },
    screenshot: 'only-on-failure',
  },
})
