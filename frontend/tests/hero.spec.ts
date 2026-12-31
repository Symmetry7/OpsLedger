import { test, expect } from "@playwright/test";
import { mkdirSync } from "node:fs";

test("hero flow survives zoom reflow and remains vertically scrollable", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 500 });
  await page.goto("/");
  await page.evaluate(() => document.fonts.ready);
  for (const zoom of [1.25, 1.5, 2]) {
    const geometry = await page.evaluate((scale) => {
      document.body.style.zoom = String(scale);
      const heading = document.querySelector("h1")!.getBoundingClientRect();
      const bar = document.querySelector(".morph")!.getBoundingClientRect();
      const stage = document.querySelector(".stage__sticky")!;
      return {
        gap: (bar.top - heading.bottom) / scale,
        scrollable: stage.scrollHeight > stage.clientHeight,
      };
    }, zoom);
    expect(geometry.gap).toBeCloseTo(28, 1);
    expect(geometry.scrollable).toBe(true);
  }
});

for (const [width, height] of [
  [1920, 1080],
  [1440, 900],
  [1366, 768],
  [390, 844],
  [1440, 500],
  [780, 422],
  [390, 400],
]) {
  test(`hero flow at ${width}x${height}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await expect(
      page.getByRole("button", { name: "Policy conflict", exact: true }),
    ).toBeVisible();
    const geometry = await page.evaluate(() => {
      const heading = document.querySelector("h1")!;
      const h = heading.getBoundingClientRect();
      const b = document.querySelector(".morph")!.getBoundingClientRect();
      const style = getComputedStyle(heading);
      return {
        gap: b.top - h.bottom,
        center: h.x + h.width / 2,
        lines: h.height / parseFloat(style.lineHeight),
        barHeight: b.height,
        fontSize: style.fontSize,
      };
    });
    expect(geometry.gap).toBeCloseTo(width <= 640 ? 20 : 28, 1);
    expect(geometry.center).toBeCloseTo(width / 2, 1);
    expect(geometry.lines).toBeCloseTo(2, 1);
    expect(geometry.barHeight).toBe(56);
    expect(geometry.fontSize).toBe(width <= 640 ? "26px" : "30px");
    await page
      .getByLabel("Ask about an order, refund or policy", { exact: true })
      .scrollIntoViewIfNeeded();
    await expect(
      page.getByRole("button", { name: "Injection test", exact: true }),
    ).toBeVisible();
    mkdirSync("../tmp/hero-verified", { recursive: true });
    await page.screenshot({
      path: `../tmp/hero-verified/${width}x${height}.png`,
      animations: "disabled",
    });
  });
}
