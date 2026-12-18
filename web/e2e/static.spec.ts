import { expect, test } from "@playwright/test";

// The static build (what GitHub Pages hosts) serves the committed bundle: 480 recordings
// and every experiment, with the in-browser engine.
test.describe("static build", () => {
  test("pages render the committed data", async ({ page }) => {
    await page.goto("/#/pipeline");
    await expect(page.getByText(/out of 480 recordings/)).toBeVisible();
    await page.goto("/#/research");
    for (const id of ["EXP-001", "EXP-005", "EXP-008", "EXP-009", "EXP-010"]) {
      await expect(page.getByText(new RegExp(`^${id} ·`))).toBeVisible();
    }
  });
});
