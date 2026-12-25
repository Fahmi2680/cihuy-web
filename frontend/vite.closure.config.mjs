import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import path from 'path'

export default defineConfig({
  plugins: [react()],
  resolve: { alias: { '@': path.resolve(__dirname, './src') } },
  server: {
    port: Number(process.env.PORT ?? 53211),
    proxy: { '/api': { target: process.env.BACKEND ?? 'http://127.0.0.1:53201', changeOrigin: true } },
  },
})