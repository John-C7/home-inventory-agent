import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev: the dashboard runs on :5173 and forwards /api to the FastAPI backend on :8000.
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/api": "http://127.0.0.1:8000" } },
  // The 3D view's three.js chunk (~560 kB) is lazy-loaded on the Map page; the main bundle is ~310 kB.
  build: { chunkSizeWarningLimit: 600 },
});
