import Ajv2020 from "ajv/dist/2020.js";
import { expect, test } from "@playwright/test";
import schema from "../../schemas/experiments.schema.json" with { type: "json" };

// The live backend serves what the CLI chain just produced (40 recordings, EXP-001 to 005),
// not the committed data, so a break anywhere from corpus to export shows up here.
const validate = new Ajv2020({ allErrors: true, strict: false }).compile(schema);

test.describe("live backend", () => {
  test("REST endpoints serve this run's chain output", async ({ request }) => {
    const health = await (await request.get("/api/health")).json();
    expect(health).toMatchObject({ status: "ok", engine: "python", transmit_capability: false });

    const bundle = await (await request.get("/api/experiments")).json();
    expect(validate(bundle), JSON.stringify(validate.errors)).toBe(true);
    expect(Object.keys(bundle).sort()).toEqual([
      "EXP-001-modulation-classification",
      "EXP-002-window-leakage",
      "EXP-003-snr-estimation",
      "EXP-004-interference-detection",
      "EXP-005-link-validation",
    ]);

    const dataset = await (await request.get("/api/dataset")).json();
    expect(dataset).toMatchObject({ n_recordings: 40, n_windows: 280 });
    expect(dataset.sha256).toBeUndefined();
    const q = await (await request.get("/api/quarantine")).json();
    expect(q.n).toBe(40);
    const sources = await (await request.get("/api/sources")).json();
    expect(sources.length).toBeGreaterThan(40); // the simulator plus every recording
  });

  test("the spectrum analyser streams frames over the WebSocket", async ({ page }) => {
    const ws = page.waitForEvent("websocket", (w) => w.url().endsWith("/ws/stream"));
    await page.goto("/#/spectrum");
    const socket = await ws;
    const frame = await socket.waitForEvent("framereceived", { timeout: 10_000 });
    const body = JSON.parse(String(frame.payload));
    expect(body.error).toBeUndefined();
    expect(body.provenance).toBe("SIMULATED");
  });

  test("pages render the chain's data", async ({ page }) => {
    await page.goto("/#/pipeline");
    await expect(page.getByText(/out of 40 recordings/)).toBeVisible();
    await page.goto("/#/research");
    await expect(page.getByText("EXP-001 · Modulation classification")).toBeVisible();
    await expect(page.getByText(/^EXP-010 ·/)).toHaveCount(0);
  });
});
