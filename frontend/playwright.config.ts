import { defineConfig } from '@playwright/test'
const testPort = Number(process.env.CIHUY_E2E_PORT ?? 54173)
if (!Number.isInteger(testPort) || testPort < 49152 || testPort > 65535) {
  throw new Error('CIHUY_E2E_PORT harus port uji tersendiri antara 49152 dan 65535.')
}
export default defineConfig({
  testDir: './src/tests/e2e', workers: 1, fullyParallel: false, retries: 0,
  timeout: 60_000, expect: { timeout: 6000 }, reporter: 'list',
  use: {
    browserName: 'chromium', baseURL: `http://localhost:${testPort}`,
    viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1,
    launchOptions: { args: ['--host-resolver-rules=MAP localhost 127.0.0.1'] },
    screenshot: 'only-on-failure',
  },
})
