// Usa la instancia de Vite que prepara el ejecutor de pruebas.
import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests',
  testMatch: '**/*.spec.ts',
  timeout: 75_000,
  workers: 1,
  use: { baseURL: process.env.E2E_URL, channel: 'chrome', trace: 'retain-on-failure' },
})
