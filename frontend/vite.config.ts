import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { loadEnv } from 'vite';

export default defineConfig(({ mode }) => {
  const apiProxy =
    process.env.TASKFLOWX_API_PROXY ??
    loadEnv(mode, process.cwd(), 'TASKFLOWX_').TASKFLOWX_API_PROXY ??
    'http://127.0.0.1:8000';

  return {
    plugins: [react(), tailwindcss()],
    server: {
      proxy: {
        '/health': apiProxy,
        '/api': {
          target: apiProxy,
          ws: true,
        },
      },
    },
    test: {
      environment: 'jsdom',
      setupFiles: ['./src/tests/setup.ts'],
      clearMocks: true,
      exclude: ['node_modules/**', 'e2e/**'],
    },
  };
});
