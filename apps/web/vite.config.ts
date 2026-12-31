import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// A hosted build without the API URL would silently call localhost in visitors' browsers.
if (process.env.VERCEL && !process.env.VITE_API_BASE_URL?.startsWith('https://')) {
  throw new Error('Set VITE_API_BASE_URL to the https:// URL of the API in the Vercel project settings.');
}

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    host: true
  }
});
