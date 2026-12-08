import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The FastAPI backend serves the built SPA from frontend/dist in production and
// proxies API calls during development, so no absolute URLs or CORS are needed.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: false,
      },
    },
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    sourcemap: false,
  },
});
