import { defineConfig, devices } from '@playwright/test';
import path from 'path';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const isCI = !!process.env.CI;

// Resolve paths relative to this config file
const backendDir = path.resolve(__dirname, '../../backend');
const frontendDir = path.resolve(__dirname, '..');
const projectRoot = path.resolve(__dirname, '../../..');

// In CI, Python deps are installed globally via setup-python; locally we use a venv
const backendCommand = isCI
  ? `PYTHONPATH="${backendDir}" uvicorn app.main:app --host 0.0.0.0 --port 8000`
  : `source ${projectRoot}/webapp/backend/venv/bin/activate && PYTHONPATH="${backendDir}" uvicorn app.main:app --host 0.0.0.0 --port 8000`;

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
      cwd: backendDir,
      port: 8000,
      reuseExistingServer: true,
      timeout: 30_000,
    },
    {
      command: 'npm run dev',
      cwd: frontendDir,
      url: 'http://localhost:3000',
      reuseExistingServer: true,
      timeout: 15_000,
    },
  ],
});
