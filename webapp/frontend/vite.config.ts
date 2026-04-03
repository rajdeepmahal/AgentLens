import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Backend target: uses VITE_API_TARGET env var when running in Docker,
// falls back to localhost for bare-metal development (start.sh / start.bat).
const apiTarget = process.env.VITE_API_TARGET || 'http://127.0.0.1:8000'
const wsTarget = apiTarget.replace(/^http/, 'ws')

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    proxy: {
      '/api': {
        target: apiTarget,
        changeOrigin: true,
      },
      '/ws': {
        target: wsTarget,
        ws: true,
      },
    },
  },
})
