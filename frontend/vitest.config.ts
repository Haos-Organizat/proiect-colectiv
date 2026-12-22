import path from 'node:path';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

// Teste de interfață: rulează în jsdom, cu backend-ul simulat din src/api/mock/
// (VITE_USE_MOCKS=true), deci nu au nevoie de Flask, Supabase sau Docker.
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(import.meta.dirname, './src'),
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    css: false,
    restoreMocks: true,
    env: { VITE_USE_MOCKS: 'true' },
    testTimeout: 15000,
  },
});
