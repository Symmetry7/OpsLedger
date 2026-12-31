import { test, expect } from "@playwright/test";

const count = async (page: import("@playwright/test").Page) =>
  Number(await page.locator(".ops-orb canvas").getAttribute("data-draw-count"));

async function instrument(page: import("@playwright/test").Page) {
  await page.addInitScript(() => {
    const draw = WebGLRenderingContext.prototype.drawArrays;
    WebGLRenderingContext.prototype.drawArrays = function (...args) {
      const canvas = this.canvas;
      if (canvas instanceof HTMLCanvasElement)
        canvas.dataset.drawCount = String(
          Number(canvas.dataset.drawCount || 0) + 1,
        );
      return draw.apply(this, args);
    };
  });
}

test("orb has transparent black corners around its visible sphere", async ({
  page,
}) => {
  await page.addInitScript(() => {
    const draw = WebGLRenderingContext.prototype.drawArrays;
    WebGLRenderingContext.prototype.drawArrays = function (...args) {
      const result = draw.apply(this, args);
      const canvas = this.canvas;
      if (canvas instanceof HTMLCanvasElement && !canvas.dataset.orbPixels) {
        // Read immediately: the compositor may clear the drawing buffer later.
        const points = [
          [0, 0],
          [this.drawingBufferWidth - 1, 0],
          [0, this.drawingBufferHeight - 1],
          [this.drawingBufferWidth - 1, this.drawingBufferHeight - 1],
          [
            Math.floor(this.drawingBufferWidth / 2),
            Math.floor(this.drawingBufferHeight / 2),
          ],
        ];
        const pixels = points.map(([x, y]) => {
          const pixel = new Uint8Array(4);
          this.readPixels(x, y, 1, 1, this.RGBA, this.UNSIGNED_BYTE, pixel);
          return Array.from(pixel);
        });
        canvas.dataset.orbPixels = JSON.stringify(pixels);
        canvas.dataset.premultiplied = String(
          this.getContextAttributes()?.premultipliedAlpha,
        );
      }
      return result;
    };
  });
  await page.goto("/");
  const canvas = page.locator(".ops-orb canvas");
  await expect(canvas).toHaveAttribute("data-ready", "true");
  await expect(canvas).toHaveAttribute("data-premultiplied", "true");
  await expect(canvas).toHaveCSS("clip-path", "circle(50%)");
  const pixels = JSON.parse((await canvas.getAttribute("data-orb-pixels"))!);
  expect(pixels.slice(0, 4)).toEqual(Array(4).fill([0, 0, 0, 0]));
  expect(pixels[4][3]).toBe(255);
  expect(pixels[4].slice(0, 3).some((value: number) => value > 0)).toBe(true);
});

test("orb animates without changing its drawing-buffer size", async ({
  page,
}) => {
  await instrument(page);
  await page.goto("/");
  const canvas = page.locator(".ops-orb canvas");
  await expect(canvas).toHaveAttribute("data-ready", "true");
  const size = await canvas.evaluate((c: HTMLCanvasElement) => [
    c.width,
    c.height,
  ]);
  const before = await count(page);
  await expect.poll(() => count(page)).toBeGreaterThan(before + 2);
  expect(
    await canvas.evaluate((c: HTMLCanvasElement) => [c.width, c.height]),
  ).toEqual(size);
  await page.setViewportSize({ width: 390, height: 844 });
  await expect
    .poll(() => canvas.evaluate((c: HTMLCanvasElement) => c.width))
    .toBeLessThan(size[0]);
});

test("reduced motion draws a static orb and responds to preference changes", async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await instrument(page);
  await page.goto("/");
  await expect(page.locator(".ops-orb canvas")).toHaveAttribute(
    "data-ready",
    "true",
  );
  await page.waitForTimeout(150);
  const before = await count(page);
  await page.waitForTimeout(200);
  expect(await count(page)).toBe(before);
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await expect.poll(() => count(page)).toBeGreaterThan(before + 2);
});

test("hidden-page visibility stops the decorative rendering loop", async ({
  page,
}) => {
  await instrument(page);
  await page.goto("/");
  await expect(page.locator(".ops-orb canvas")).toHaveAttribute(
    "data-ready",
    "true",
  );
  await page.evaluate(() => {
    Object.defineProperty(document, "hidden", {
      configurable: true,
      get: () => true,
    });
    document.dispatchEvent(new Event("visibilitychange"));
  });
  const before = await count(page);
  await page.waitForTimeout(200);
  expect(await count(page)).toBe(before);
  await page.evaluate(() => {
    Object.defineProperty(document, "hidden", {
      configurable: true,
      get: () => false,
    });
    document.dispatchEvent(new Event("visibilitychange"));
  });
  await expect.poll(() => count(page)).toBeGreaterThan(before + 2);
});

test("SVG fallback remains visible when WebGL is unavailable", async ({
  page,
}) => {
  await page.addInitScript(() => {
    const original = HTMLCanvasElement.prototype.getContext;
    Object.defineProperty(HTMLCanvasElement.prototype, "getContext", {
      value: function (kind: string, ...args: unknown[]) {
        return kind === "webgl"
          ? null
          : Reflect.apply(original, this, [kind, ...args]);
      },
    });
  });
  await page.goto("/");
  await expect(page.locator(".ops-orb canvas")).not.toHaveAttribute(
    "data-ready",
  );
  await expect(page.locator(".ops-orb-fallback")).toHaveCSS("opacity", "1");
  await expect(
    page.getByLabel("Ask about an order, refund or policy", { exact: true }),
  ).toBeEditable();
});

test("lost WebGL context exposes the fallback and keeps the input usable", async ({
  page,
}) => {
  await page.goto("/");
  const canvas = page.locator(".ops-orb canvas");
  await expect(canvas).toHaveAttribute("data-ready", "true");
  await canvas.evaluate((c: HTMLCanvasElement) => {
    c.getContext("webgl")!.getExtension("WEBGL_lose_context")!.loseContext();
  });
  await expect(canvas).not.toHaveAttribute("data-ready");
  await expect(page.locator(".ops-orb-fallback")).toHaveCSS("opacity", "1");
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(canvas).not.toHaveAttribute("data-ready");
  await expect(
    page.getByLabel("Ask about an order, refund or policy", { exact: true }),
  ).toBeEditable();
});
