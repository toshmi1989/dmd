import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

// Dizayn-tizim fayllari (tokens.css, components.css, screens.css) ../design dan olinadi — nusxa ko‘chirilmaydi.
export default defineConfig({
  plugins: [react()],
  base: './',
  server: {
    fs: { allow: ['..'] },
    proxy: { '/api': process.env.DMD_API ?? 'http://127.0.0.1:8765' },
  },
  build: { outDir: 'dist', emptyOutDir: true },
  test: { include: ['src/**/*.test.ts'], environment: 'node' },
});
