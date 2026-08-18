import path from "node:path"
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  base: '/app/',
  plugins: [react()],
  resolve: {
    alias: { "@": path.resolve(__dirname, "./src") },
  },
  server: {
    port: 5173,
    proxy: {
      '/api':          { target: 'http://localhost:8000', changeOrigin: true },
      '/enterprise':   { target: 'http://localhost:8000', changeOrigin: true },
      '/health':       { target: 'http://localhost:8000', changeOrigin: true },
      '/ws':           { target: 'ws://localhost:8000',   ws: true, changeOrigin: true },
    },
  },
  build: {
    outDir: '../presentation/web/static/shadcn-dist',
    emptyOutDir: true,
  },
})
