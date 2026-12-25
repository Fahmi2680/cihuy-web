import { defineConfig } from '@playwright/test'

const runRoot = (globalThis as { process?: { env: Record<string, string | undefined> } }).process?.env.BB_RUN_ROOT

if (!runRoot) {
  throw new Error('BB_RUN_ROOT environment variable is required')
}

export default defineConfig({
  testDir: './src/tests/e2e-blackbox/audit-full',
  workers: 1,
  fullyParallel: false,
  retries: 0,
  timeout: 90_000,
  expect: { timeout: 10_000 },
  reporter: [
    ['list'],
    ['json', { output: `${runRoot}/playwright-results.json` }],
  ],
  use: {
    browserName: 'chromium',
    baseURL: 'http://127.0.0.1:49814',
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: 1,
    launchOptions: { args: ['--host-resolver-rules=MAP localhost 127.0.0.1'] },
    screenshot: 'only-on-failure',
  },
})