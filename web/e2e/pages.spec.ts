import { expect, test, type ConsoleMessage, type Page } from "@playwright/test";

// Every page of the lab renders, says its data is simulated, and logs no errors,
// against the static build and against the live backend.
const PAGES = [
  { id: "overview", badge: false },
  { id: "spectrum", badge: true },
  { id: "link", badge: true },
  { id: "adc", badge: true },
  { id: "monitoring", badge: false },
  { id: "pipeline", badge: true },
  { id: "research", badge: true },
  { id: "roadmap", badge: false },
];

// The one expected error: the static build probes /api/health to see whether a Python
// backend is present, gets a 404 from the file server, and falls back to the browser engine.
function isExpected(msg: ConsoleMessage, project: string): boolean {
  return project === "static" && /Failed to load resource.*404/.test(msg.text()) && msg.location().url.endsWith("/api/health");
}

async function collectErrors(page: Page, project: string): Promise<string[]> {
  const errors: string[] = [];
  page.on("console", (m) => {
    if (m.type() === "error" && !isExpected(m, project)) errors.push(`${m.text()} @ ${m.location().url}`);
  });
  page.on("pageerror", (e) => errors.push(e.message));
  return errors;
}

for (const p of PAGES) {
  test(`${p.id} renders without errors`, async ({ page }, info) => {
    const errors = await collectErrors(page, info.project.name);
    await page.goto(`/#/${p.id}`);
    await expect(page.locator("h1").first()).toBeVisible();
    const engine = info.project.name === "live" ? "Python engine · FastAPI WebSocket" : "In-browser engine (TypeScript port)";
    await expect(page.locator(".engine").first()).toHaveText(engine);
    if (p.badge) await expect(page.getByText("SIMULATED DATA").first()).toBeVisible();
    await page.waitForTimeout(500); // let late fetches and the first stream frames land
    expect(errors).toEqual([]);
  });
}
