import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    // En dev, el frontend corre en :5173 y el backend (FastAPI) en :5174.
    // Proxiamos /api/* al backend para evitar CORS y que el frontend use rutas relativas.
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:5174',
        changeOrigin: true,
      },
    },
  },
})
