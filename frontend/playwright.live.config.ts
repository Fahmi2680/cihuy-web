import { defineConfig } from '@playwright/test'

// Temporary headed acceptance config: not used by production or CI.
const testPort = Number(process.env.CIHUY_E2E_PORT ?? 54173)
if (!Number.isInteger(testPort) || testPort < 49152 || testPort > 65535) {
  throw new Error('CIHUY_E2E_PORT harus port uji tersendiri antara 49152 dan 65535.')
}

export default defineConfig({
  testDir: './src/tests/e2e-live',
  workers: 1,
  fullyParallel: false,
  retries: 0,
  timeout: 300_000,
  expect: { timeout: 10_000 },
  reporter: 'list',
  use: {
    browserName: 'chromium',
    headless: false,
    baseURL: `http://localhost:${testPort}`,
    viewport: null,
    launchOptions: {
      headless: false,
      slowMo: 600,
      args: [
        '--start-maximized',
        '--window-size=1440,900',
        '--host-resolver-rules=MAP localhost 127.0.0.1',
      ],
    },
    screenshot: 'off',
    trace: 'off',
  },
})
