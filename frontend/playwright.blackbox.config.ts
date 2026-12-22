import { defineConfig } from '@playwright/test'

const env = (globalThis as { process?: { env: Record<string, string | undefined> } }).process?.env
const runRoot = env?.BB_RUN_ROOT

if (!runRoot) {
  throw new Error('BB_RUN_ROOT environment variable is required')
}

export default defineConfig({
  testDir: './src/tests/e2e-blackbox',
  testMatch: /[\\/]e2e-blackbox[\\/]bb-[^\\/]+\.spec\.ts$/,
  workers: 1,
  fullyParallel: false,
  retries: 0,
  timeout: 90_000,
  expect: { timeout: 10_000 },
  reporter: [
    ['list'],
    ['json', { outputFile: `${runRoot}/playwright-results.json` }],
  ],
  use: {
    browserName: 'chromium',
    baseURL: `http://127.0.0.1:${env?.BB_PORT ?? '54173'}`,
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: 1,
    launchOptions: { args: ['--host-resolver-rules=MAP localhost 127.0.0.1'] },
    screenshot: 'only-on-failure',
  },
})