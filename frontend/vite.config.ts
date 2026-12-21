import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// Vite dev server and build config:
// - Proxies /api and /health to the local FastAPI backend during development.
// - Splits heavy vendor libraries (React, Recharts, React Flow) into separate chunks.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
      "/health": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          "charts-vendor": ["recharts"],
          "flow-vendor": ["@xyflow/react"],
        },
      },
    },
  },
});
