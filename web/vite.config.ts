import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// BASE_PATH lets the same build serve from GitHub Pages (/openrf-intelligence-lab/)
// or from the Python server (/).
export default defineConfig({
  base: process.env.BASE_PATH ?? "/",
  plugins: [react()],
  server: {
    proxy: {
      "/api": "http://127.0.0.1:8000",
      "/ws": { target: "ws://127.0.0.1:8000", ws: true },
    },
  },
  // `vite preview` would otherwise inherit the dev proxy and forward /api to port 8000.
  // The preview stands in for static hosting (GitHub Pages), where there is no backend.
  preview: { proxy: {} },
  // Vitest owns src/; the Playwright specs in e2e/ run with `npm run e2e`.
  // css: true lets the palette test read styles.css.
  test: { css: true, environment: "node", include: ["src/**/*.test.ts"] },
});
