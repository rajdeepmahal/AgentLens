import { defineConfig, devices } from '@playwright/test';

const isCI = !!process.env.CI;

// In CI, Python deps are installed globally via setup-python; locally we use a venv
const backendCommand = isCI
  ? 'PYTHONPATH="$(pwd)" uvicorn app.main:app --host 0.0.0.0 --port 8000'
  : 'source webapp/backend/venv/bin/activate && PYTHONPATH="$(pwd)" uvicorn app.main:app --host 0.0.0.0 --port 8000';

export default defineConfig({
  testDir: './tests',
  fullyParallel: true,
  forbidOnly: isCI,
  retries: isCI ? 1 : 0,
  workers: isCI ? 1 : undefined,
  reporter: isCI ? 'html' : 'list',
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
      command: backendCommand,
      cwd: isCI ? '../../webapp/backend' : '../..',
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
