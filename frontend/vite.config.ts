import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react(), {
    name: 'cris-build-mode',
    apply: 'build',
    generateBundle() {
      this.emitFile({
        type: 'asset', fileName: 'cris-build-mode.txt',
        source: process.env.VITE_APP_MODE ?? '',
      })
    },
  }],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
})
