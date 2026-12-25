import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import path from 'path'

export default defineConfig({
  plugins: [react()],
  resolve: { alias: { '@': path.resolve(__dirname, './src') } },
  server: {
    port: 53002,
    proxy: {
      '/api': {
        target: process.env.CIHUY_BACKEND_TARGET || 'http://127.0.0.1:8780',
        changeOrigin: true,
        configure: (proxy) => {
          proxy.on('proxyReq', (proxyReq, req) => {
            if (req.headers.origin) proxyReq.setHeader('Origin', req.headers.origin);
          });
        },
      },
    },
  },
});
