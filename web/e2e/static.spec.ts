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
    // Phase 8 diagnostics: confusion matrices, a cluster cross-tabulation and SNR curves.
    for (const name of ["EXP-007 confusion", "EXP-009 clusters by snr_bin", "EXP-009 clusters by modulation",
      "EXP-010 confusion svm_13", "EXP-010 confusion iq_resnet_shift"]) {
      const table = page.getByRole("table", { name });
      await expect(table).toBeVisible();
      expect(await table.locator(".heat-c").count()).toBeGreaterThan(20);
    }
    await expect(page.getByText("Accuracy by SNR (validation, five re-splits pooled)")).toBeVisible();
  });
});
