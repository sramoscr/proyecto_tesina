// Hace que el navegador consuma la API del mismo origen durante el desarrollo.
import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'

const api = { target: process.env.DJANGO_URL ?? 'http://127.0.0.1:8000', changeOrigin: true }
export default defineConfig({
  plugins: [react(), tailwind()],
  server: { proxy: { '/api': api } },
  preview: { proxy: { '/api': api } },
  test: { environment: 'jsdom', include: ['tests/**/*.test.{ts,tsx}'], setupFiles: ['tests/setup.ts'] },
})
