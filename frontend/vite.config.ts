import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The read-only Python API is the only data source. In development the dev
// server proxies /api to it so the browser talks to a single origin; in
// production the same Python server hosts this build from frontend/dist.
const API_TARGET = process.env.EVOAGENT_API_URL ?? "http://127.0.0.1:8765";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: {
      "/api": {
        target: API_TARGET,
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "dist",
    sourcemap: false,
    chunkSizeWarningLimit: 900,
  },
});
