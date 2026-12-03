import path from 'node:path'
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, type ProxyOptions } from 'vite'

// Все запросы фронтенда идут на /api/* и проксируются в FastAPI (app/api.py) — CORS не нужен.
const api: Record<string, ProxyOptions> = {
  '/api': {
    target: process.env.VITE_API_TARGET ?? 'http://127.0.0.1:8000',
    changeOrigin: true,
    rewrite: (p) => p.replace(/^\/api/, ''),
  },
  // Swagger UI (/api/docs) запрашивает схему по абсолютному пути
  '/openapi.json': { target: process.env.VITE_API_TARGET ?? 'http://127.0.0.1:8000', changeOrigin: true },
}

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { '@': path.resolve(import.meta.dirname, './src') },
  },
  server: { port: 5173, proxy: api },
  preview: { port: 4173, proxy: api },
})
