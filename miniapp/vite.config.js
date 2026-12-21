import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Під час розробки (npm run dev) запити /api ідуть на бота, запущеного локально
export default defineConfig({
  plugins: [react()],
  base: './',
  server: { proxy: { '/api': 'http://127.0.0.1:8080' } },
})
