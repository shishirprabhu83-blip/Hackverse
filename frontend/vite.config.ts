import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  base: process.env.VITE_BASE_PATH || "/",
  plugins: [react()],
  server: {
    port: 5173,
    host: true,
    watch: {
      ignored: ["**/.env*", "**/.DS_Store", "**/*.db*"],
      awaitWriteFinish: { stabilityThreshold: 350, pollInterval: 100 },
    },
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
        timeout: 130000,
        proxyTimeout: 130000,
      },
      "/health": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
        timeout: 30000,
        proxyTimeout: 30000,
      },
    },
  },
});
