import { expect, test } from "@playwright/test";

// The narrow layout: a top bar with a disclosure menu, and nothing wider than the screen.
const PAGES = ["overview", "spectrum", "link", "adc", "monitoring", "pipeline", "research", "roadmap"];

test.describe("at 375px", () => {
  test.use({ viewport: { width: 375, height: 812 } });

  test("the menu opens, navigates and closes from the keyboard", async ({ page }) => {
    await page.goto("/#/overview");
    const menu = page.getByRole("button", { name: "Menu" });
    const nav = page.getByRole("navigation");
    await expect(menu).toHaveAttribute("aria-expanded", "false");
    await expect(nav).toBeHidden();

    await menu.focus();
    await page.keyboard.press("Enter");
    await expect(menu).toHaveAttribute("aria-expanded", "true");
    await expect(nav.getByRole("link", { name: "Signal Path" })).toHaveAttribute("aria-current", "page");

    await page.keyboard.press("Escape");
    await expect(nav).toBeHidden();
    await expect(menu).toBeFocused();

    await menu.click();
    await nav.getByRole("link", { name: "Data Pipeline" }).click();
    await expect(page.locator("h1")).toHaveText("From raw I/Q to analytical datasets");
    await expect(menu).toHaveAttribute("aria-expanded", "false");
    await expect(nav).toBeHidden();
  });

  test("the menu closes when focus moves past it", async ({ page }) => {
    await page.goto("/#/roadmap");
    const menu = page.getByRole("button", { name: "Menu" });
    await menu.click();
    await page.getByRole("link", { name: /Source on GitHub/ }).first().focus();
    await expect(menu).toHaveAttribute("aria-expanded", "true");
    await page.locator("#main").focus();
    await expect(menu).toHaveAttribute("aria-expanded", "false");
  });

  test("the link of the page already open returns to its top and takes focus there", async ({ page }) => {
    await page.goto("/#/research/exp-004");
    await expect(page.locator("#exp-004")).toBeInViewport();
    await page.getByRole("button", { name: "Menu" }).click();
    await page.getByRole("navigation", { name: "Lab pages" }).getByRole("link", { name: "ML Research" }).click();
    await expect(page.locator("#main")).toBeFocused();
    await expect.poll(() => page.evaluate(() => scrollY)).toBe(0);
  });

  test("tabbing backwards never leaves a control under the sticky bar", async ({ page }) => {
    await page.goto("/#/research/exp-004");
    await expect(page.locator("#exp-004 h2")).toBeFocused();
    for (let i = 0; i < 12; i++) {
      await page.keyboard.press("Shift+Tab");
      const { top, bar, what } = await page.evaluate(() => {
        const el = document.activeElement!;
        return { top: el.getBoundingClientRect().top, bar: document.querySelector(".side")!.getBoundingClientRect().bottom, what: el.outerHTML.slice(0, 120) };
      });
      expect(top, what).toBeGreaterThanOrEqual(bar);
    }
  });

  for (const id of PAGES) {
    test(`${id} does not scroll sideways`, async ({ page }) => {
      await page.goto(`/#/${id}`);
      await expect(page.locator("h1")).toBeVisible();
      await page.evaluate(() => document.fonts.ready);
      await page.waitForTimeout(500); // data arrives, then charts redraw at their panel's width
      const { content, screen } = await page.evaluate(() => ({ content: document.documentElement.scrollWidth, screen: document.documentElement.clientWidth }));
      expect(content).toBeLessThanOrEqual(screen);
    });
  }
});

test("the research index jumps to a card, and the address reopens it", async ({ page }) => {
  await page.goto("/#/research");
  await page.locator("#register").getByRole("link", { name: /EXP-003/ }).click();
  await expect(page).toHaveURL(/#\/research\/exp-003$/);
  await expect(page.locator("#exp-003")).toBeInViewport();
  await page.reload();
  await expect(page.locator("#exp-003")).toBeInViewport();
});

test("a chart reads out its values from the keyboard", async ({ page }) => {
  await page.goto("/#/research");
  const chart = page.locator("#exp-005").getByRole("group", { name: /^frame error rate against distance/ });
  await chart.focus();
  await page.keyboard.press("Home");
  await expect(chart.locator(".tip")).toContainText("distance (m): 2k");
  const said = page.locator("#exp-005 [aria-live]").filter({ hasText: "distance (m)" });
  await expect(said).toContainText(/^distance \(m\): 2k\. theory .* \d\.\d+, simulated frames \d\.\d+$/);
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("ArrowRight");
  await expect(chart.locator(".tip")).toContainText("distance (m): 5.35k");
  await page.keyboard.press("ArrowLeft");
  await expect(chart.locator(".tip")).toContainText("distance (m): 4.19k");
  await page.keyboard.press("Escape");
  await expect(chart.locator(".tip")).toHaveCount(0);
  await expect(chart).toBeFocused();
});

test.describe("at 320px", () => {
  test.use({ viewport: { width: 320, height: 640 } });
  for (const id of ["adc", "monitoring", "pipeline", "roadmap"]) {
    test(`${id} tables show every cell whole`, async ({ page }) => {
      await page.goto(`/#/${id}`);
      await expect(page.locator("table.t.cards").first()).toBeVisible();
      await page.evaluate(() => document.fonts.ready);
      const cut = await page.locator("table.t.cards td").evaluateAll((cells) => cells.flatMap((td) => {
        const text = document.createRange();
        text.selectNodeContents(td);
        const wrap = td.closest(".t-wrap")!.getBoundingClientRect();
        return text.getBoundingClientRect().right > wrap.right + 0.5 ? [td.textContent] : [];
      }));
      expect(cut).toEqual([]);
    });
  }
});
