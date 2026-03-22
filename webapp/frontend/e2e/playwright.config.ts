import { defineConfig, devices } from '@playwright/test';

export default defineConfig({
  testDir: './tests',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  workers: process.env.CI ? 1 : undefined,
  reporter: process.env.CI ? 'html' : 'list',
  timeout: 30_000,

  use: {
    baseURL: 'http://localhost:3000',
    trace: 'on-first-retry',
    screenshot: 'only-on-failure',
  },

  projects: [
    {
      name: 'chromium',
      use: { ...devices['Desktop Chrome'] },
    },
  ],

  /* Start both servers if not already running */
  webServer: [
    {
      command: 'cd ../.. && source webapp/backend/venv/bin/activate && PYTHONPATH="$(pwd)" uvicorn app.main:app --host 0.0.0.0 --port 8000',
      cwd: '../../webapp/backend',
      port: 8000,
      reuseExistingServer: true,
      timeout: 30_000,
    },
    {
      command: 'npm run dev',
      cwd: '..',
      url: 'http://localhost:3000',
      reuseExistingServer: true,
      timeout: 15_000,
    },
  ],
});
