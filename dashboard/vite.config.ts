import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// In dev the API runs on :8000. In docker nginx does the same routing.
const api = process.env.VITE_DEV_API ?? 'http://localhost:8000'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: api, rewrite: (p) => p.replace(/^\/api/, '') },
      '/ws': { target: api.replace(/^http/, 'ws'), ws: true },
    },
  },
  build: {
    // three.js is big, but it's only loaded lazily on the 3D page
    chunkSizeWarningLimit: 1500,
  },
})
