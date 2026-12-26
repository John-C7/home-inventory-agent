import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev: the dashboard runs on :5173 and forwards /api to the FastAPI backend on :8000.
export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/api": "http://127.0.0.1:8000" } },
  // Pages are split (spec 053), so the first load is the shell and Find. A chunk over this is worth a look.
  build: { chunkSizeWarningLimit: 400 },
});
