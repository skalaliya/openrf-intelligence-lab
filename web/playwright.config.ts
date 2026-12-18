import { defineConfig, devices } from "@playwright/test";

// Two targets, one set of specs:
//   static: the production build served as files (what GitHub Pages hosts), with the
//           committed web/public/data, so the in-browser engine is used.
//   live:   `openrf serve` (FastAPI + WebSocket) pointed at a corpus and results that
//           e2e/run.sh has just built through the whole CLI chain in a temporary directory.
// Own ports, never reusing a running server: other sessions may hold 5173 or 8000.
const STATIC_PORT = 4791;
const LIVE_PORT = 8791;
const chain = process.env.OPENRF_E2E_ROOT;
if (!chain) throw new Error("OPENRF_E2E_ROOT is not set: run the browser tests with `npm run e2e`");

export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: { ...devices["Desktop Chrome"], trace: "retain-on-failure" },
  projects: [
    { name: "static", testIgnore: /live\.spec/, use: { baseURL: `http://127.0.0.1:${STATIC_PORT}` } },
    { name: "live", testIgnore: /static\.spec/, use: { baseURL: `http://127.0.0.1:${LIVE_PORT}` } },
  ],
  webServer: [
    {
      command: `npx vite preview --host 127.0.0.1 --port ${STATIC_PORT} --strictPort`,
      url: `http://127.0.0.1:${STATIC_PORT}`,
      reuseExistingServer: false,
    },
    {
      command: `uv run --directory .. openrf serve --host 127.0.0.1 --port ${LIVE_PORT}`,
      url: `http://127.0.0.1:${LIVE_PORT}/api/health`,
      reuseExistingServer: false,
      env: { OPENRF_DATA: `${chain}/data`, OPENRF_EXPERIMENTS: `${chain}/experiments` },
    },
  ],
});
