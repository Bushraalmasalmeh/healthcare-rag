import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The FastAPI app serves the built files from /static and index.html at "/".
const api = ['/ask', '/search', '/documents', '/health', '/stats', '/auth', '/admin', '/config']
export default defineConfig(({ command }) => ({
  plugins: [react()],
  base: command === 'build' ? '/static/' : '/',
  build: { outDir: 'dist', emptyOutDir: true },
  server: { port: 5173, proxy: Object.fromEntries(api.map((p) => [p, 'http://127.0.0.1:8000'])) },
}))
