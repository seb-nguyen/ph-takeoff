import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  // In dev the FastAPI backend runs on its own port. Proxying /api keeps the
  // browser on one origin, so local development needs no CORS setup.
  server: { proxy: { '/api': 'http://localhost:8000' } },
})
