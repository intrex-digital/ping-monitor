import { fileURLToPath, URL } from 'node:url'

import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    // The dev server proxies the API to the local backend so the UI uses the same
    // relative paths in development and in the packaged application.
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        ws: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            { name: 'charts', test: /node_modules[/\\\\](recharts|d3-[^/\\\\]+)[/\\\\]/ },
            { name: 'react', test: /node_modules[/\\\\](react|react-dom|react-router)[/\\\\]/ },
            { name: 'query', test: /node_modules[/\\\\]@tanstack[/\\\\]/ },
            { name: 'icons', test: /node_modules[/\\\\]lucide-react[/\\\\]/ },
          ],
        },
      },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./vitest.setup.ts'],
    include: ['src/**/*.{test,spec}.{ts,tsx}'],
    css: true,
    // Threads avoid spawning a child process per test file, which is faster on Windows and
    // works in locked-down environments where process spawning is restricted.
    pool: 'threads',
  },
})
