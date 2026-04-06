import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { clearStaleSessionOnRestart } from './api/client'

// Detect backend restarts and wipe stale sessionStorage before React mounts.
// This is fire-and-forget: if the backend is unreachable the app still loads
// normally (with potentially stale data — the upload will fail gracefully).
clearStaleSessionOnRestart().then(() => {
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <App />
    </StrictMode>,
  )
})
