import { expect, test } from "@playwright/test";

test.use({ storageState: { cookies: [], origins: [] } });

const embed = "https://www.youtube-nocookie.com/embed/sd15Tee82K4";
const watch = "https://www.youtube.com/watch?v=sd15Tee82K4";

test("first visit displays the actual walkthrough and Start exploring persists dismissal", async ({
  page,
}) => {
  await page.route(embed, (route) =>
    route.fulfill({ body: "", contentType: "text/html" }),
  );
  await page.goto("/");
  const welcome = page.getByRole("dialog", { name: "Meet OpsLedger." });
  await expect(welcome).toBeVisible();
  await expect(welcome).toHaveAccessibleDescription(
    "See how OpsLedger handles support requests, policy decisions and human-approved refunds.",
  );
  await expect(welcome.locator("iframe")).toHaveAttribute("src", embed);
  const playerPolicy = await welcome.locator("iframe").getAttribute("allow");
  expect(playerPolicy).not.toContain("autoplay");
  await expect(
    welcome.getByRole("button", { name: "Start exploring" }),
  ).toBeFocused();
  await welcome.getByRole("button", { name: "Start exploring" }).click();
  await expect(welcome).toHaveCount(0);
  await expect(
    page.locator('iframe[title="OpsLedger product walkthrough"]'),
  ).toHaveCount(0);
  await page.reload();
  await expect(page.locator("#ticket-input")).toBeEnabled();
  await expect(welcome).toHaveCount(0);
});

test("close works without storage and removes the player immediately", async ({
  page,
}) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, "localStorage", {
      get() {
        throw new DOMException("Storage denied", "SecurityError");
      },
    });
  });
  await page.route(embed, (route) => route.abort());
  await page.goto("/");
  const welcome = page.getByRole("dialog", { name: "Meet OpsLedger." });
  await welcome.getByRole("button", { name: "Close welcome video" }).click();
  await expect(welcome).toHaveCount(0);
  await expect(page.locator("#ticket-input")).toBeEnabled();
});

test("keyboard focus stays within the modal and Escape restores the workspace", async ({
  page,
}) => {
  await page.route(embed, (route) =>
    route.fulfill({ body: "", contentType: "text/html" }),
  );
  await page.goto("/");
  const welcome = page.getByRole("dialog", { name: "Meet OpsLedger." });
  const start = welcome.getByRole("button", { name: "Start exploring" });
  const close = welcome.getByRole("button", { name: "Close welcome video" });
  await expect(start).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(close).toBeFocused();
  await page.keyboard.press("Shift+Tab");
  await expect(start).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(welcome).toHaveCount(0);
  await expect
    .poll(() =>
      page.evaluate(() => document.activeElement?.matches("#ticket-input, h1")),
    )
    .toBe(true);
  await page.reload();
  await expect(welcome).toHaveCount(0);
});

test("Help reopens the video and the YouTube link works as an embed fallback", async ({
  page,
}) => {
  await page.route(embed, (route) => route.abort());
  await page.goto("/");
  const welcome = page.getByRole("dialog", { name: "Meet OpsLedger." });
  await welcome.getByRole("button", { name: "Close welcome video" }).click();
  await page.getByRole("button", { name: "Help", exact: true }).click();
  const help = page.getByRole("complementary", { name: "Workspace help" });
  const trigger = help.getByRole("button", { name: "Watch the walkthrough" });
  await trigger.click();
  const fallback = welcome.getByRole("link", {
    name: "Watch on YouTube (opens in a new tab)",
  });
  await expect(fallback).toHaveAttribute("href", watch);
  await expect(fallback).toHaveAttribute("target", "_blank");
  await page
    .context()
    .route(watch, (route) =>
      route.fulfill({ body: "YouTube fallback", contentType: "text/plain" }),
    );
  const tabPromise = page.waitForEvent("popup");
  await fallback.click();
  const tab = await tabPromise;
  await expect(tab).toHaveURL(watch);
  await tab.close();
  await welcome.getByRole("button", { name: "Close welcome video" }).click();
  await expect(trigger).toBeFocused();
});

test("mobile Help and short, zoomed player keep dismissal reachable", async ({
  page,
}) => {
  await page.route(embed, (route) =>
    route.fulfill({ body: "", contentType: "text/html" }),
  );
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 360, height: 420 });
  await page.goto("/");
  const welcome = page.getByRole("dialog", { name: "Meet OpsLedger." });
  const frame = welcome.locator("iframe");
  const box = await frame.boundingBox();
  expect(box!.width / box!.height).toBeCloseTo(16 / 9, 2);
  expect(
    await welcome.evaluate(
      (element) => getComputedStyle(element).animationName,
    ),
  ).toBe("none");
  await page.evaluate(() => {
    document.body.style.zoom = "2";
  });
  const close = welcome.getByRole("button", { name: "Close welcome video" });
  await expect(close).toBeInViewport();
  await close.click();
  await page.evaluate(() => {
    document.body.style.zoom = "";
  });
  await page.getByRole("button", { name: "Workspace menu" }).click();
  const help = page.getByRole("button", { name: "Help", exact: true });
  await help.click();
  await page.getByRole("button", { name: "Watch the walkthrough" }).click();
  await expect(welcome).toBeVisible();
  await welcome.getByRole("button", { name: "Start exploring" }).click();
  await expect(welcome).toHaveCount(0);
});
