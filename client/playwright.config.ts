import { defineConfig } from '@playwright/test'
export default defineConfig({
  timeout: 15000,
  expect: { timeout: 3500 },
  testDir: 'e2e',
  workers: 1,
  use: {
    baseURL: 'http://127.0.0.1:4178',
    launchOptions: { executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE },
  },
  webServer: [
    {
      command: '.venv/bin/python -m scripts.browser_demo',
      cwd: '../server',
      url: 'http://127.0.0.1:8417/health',
      reuseExistingServer: false,
    },
    {
      env: { PLANNER_SERVER: 'http://127.0.0.1:8417' },
      command: 'npm run dev -- --host 127.0.0.1 --port 4178 --strictPort',
      url: 'http://127.0.0.1:4178',
      reuseExistingServer: false,
    },
  ],
})
