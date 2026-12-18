// Regenerate docs/screenshots from the static build with the committed data.
// Not part of any test run. Usage: npm run build && npm run screenshots [page ...]
// Live pages (spectrum, link, adc, monitoring, overview) look best taken from
// `openrf serve`, where the Python engine fills the waterfall faster.
import { spawn } from "node:child_process";
import { setTimeout as sleep } from "node:timers/promises";
import { chromium } from "@playwright/test";

const PORT = 4798;
const OUT = new URL("../../docs/screenshots/", import.meta.url).pathname;
// Same file names and sizes as the originals, so README links and layout hold.
const PAGES = { overview: 1000, spectrum: 1000, link: 1000, adc: 1000, monitoring: 1000, pipeline: 1000, research: 1100, roadmap: 1000 };

const server = spawn("npx", ["vite", "preview", "--host", "127.0.0.1", "--port", String(PORT), "--strictPort"], { stdio: "ignore" });
try {
  await sleep(2500);
  const browser = await chromium.launch();
  const only = process.argv.slice(2);
  for (const [name, height] of Object.entries(PAGES).filter(([n]) => !only.length || only.includes(n))) {
    const page = await browser.newPage({ viewport: { width: 1600, height } });
    await page.goto(`http://127.0.0.1:${PORT}/#/${name}`);
    await page.locator("h1").first().waitFor();
    await sleep(name === "spectrum" ? 9000 : 800); // let live charts fill
    await page.screenshot({ path: `${OUT}${name}.png` });
    await page.close();
    console.log(`wrote docs/screenshots/${name}.png`);
  }
  await browser.close();
} finally {
  server.kill();
}
