import { mkdirSync } from "node:fs";
import path from "node:path";
import { expect, test, type Page } from "@playwright/test";

const evidence = process.env.OPSLEDGER_POLISH_EVIDENCE;
const stage = process.env.OPSLEDGER_POLISH_CAPTURE_STAGE ?? "after";
const sizes = [
  [1920, 1080],
  [1440, 900],
  [1366, 768],
  [768, 1024],
  [390, 844],
  [360, 800],
] as const;

test("identical-viewport homepage screenshots", async ({ page }) => {
  test.skip(!evidence, "Capture directory not specified");
  await page.emulateMedia({ reducedMotion: "reduce" });
  for (const [width, height] of sizes) {
    await page.setViewportSize({ width, height });
    await page.goto("/");
    await expect(page.locator("#ticket-input")).toBeEnabled();
    if (stage !== "before" && width >= 641) {
      await expect(
        page.getByRole("button", { name: "Ledger", exact: true }),
      ).toBeInViewport();
    }
    await page.evaluate(() => document.fonts.ready);
    await expect(
      page.locator(".ops-orb canvas[data-ready=true]"),
    ).toBeVisible();
    const geometry = await page.evaluate(() => {
      const heading = document.querySelector("h1")!.getBoundingClientRect();
      const composer = document
        .querySelector(".morph")!
        .getBoundingClientRect();
      return {
        gap: composer.top - heading.bottom,
        overflow: document.documentElement.scrollWidth > innerWidth,
      };
    });
    expect(geometry.gap).toBeCloseTo(width <= 640 ? 20 : 28, 1);
    expect(geometry.overflow).toBe(false);
    const directory = path.join(evidence!, stage);
    mkdirSync(directory, { recursive: true });
    await page.screenshot({
      path: path.join(directory, "home-" + width + "x" + height + ".png"),
      animations: "disabled",
    });
  }
});

const backend = process.env.OPSLEDGER_TEST_API ?? "http://127.0.0.1:8010";

async function send(page: Page, text: string) {
  await page.locator("#ticket-input").fill(text);
  await page.getByRole("button", { name: "Send ticket message" }).click();
  await expect(page.locator(".chat")).toHaveAttribute("aria-busy", "false");
}

test("capture the finished product surfaces with verified fixture data", async ({
  page,
  request,
}) => {
  test.skip(
    !evidence || stage === "before",
    "Final evidence directory not specified",
  );
  expect((await request.post(backend + "/__test/reset")).ok()).toBe(true);
  await page.clock.setFixedTime(new Date("2026-12-31T10:00:00Z"));
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/");
  await expect(page.locator("#ticket-input")).toBeEnabled();
  await page.evaluate(() => document.fonts.ready);

  const directory = path.join(evidence!, "after");
  mkdirSync(directory, { recursive: true });
  const shot = (name: string) =>
    page.screenshot({
      path: path.join(directory, name + ".png"),
      animations: "disabled",
    });

  await page.getByRole("button", { name: "Help", exact: true }).click();
  const help = page.getByRole("complementary", { name: "Workspace help" });
  const playerReady = page
    .waitForEvent("requestfinished", {
      predicate: (request) =>
        request.url() === "https://www.youtube-nocookie.com/embed/sd15Tee82K4",
      timeout: 5000,
    })
    .catch(() => null);
  await help.getByRole("button", { name: "Watch the walkthrough" }).click();
  const welcome = page.getByRole("dialog", { name: "Meet OpsLedger." });
  await expect(welcome.locator("iframe")).toBeVisible();
  await playerReady;
  await shot("welcome");
  await welcome.getByRole("button", { name: "Start exploring" }).click();
  await help.getByRole("button", { name: "Close help" }).click();

  await send(page, "Track ORD-0004");
  await expect(
    page.getByRole("region", { name: "Verified order" }),
  ).toContainText("Ergonomic desk chair");
  await shot("chat");
  await send(page, "Can I return it? It is unused.");
  await page.getByRole("button", { name: "Review INR 237.49 refund" }).click();
  const approval = page.getByRole("dialog", { name: "Confirm refund" });
  const inspection = approval.getByRole("checkbox");
  const confirm = approval.getByRole("button", {
    name: "Confirm INR 237.49 refund",
  });
  await expect(inspection).not.toBeChecked();
  await expect(confirm).toBeDisabled();
  await shot("approval");
  await page.setViewportSize({ width: 360, height: 500 });
  await expect(confirm).toBeInViewport();
  await shot("approval-short-mobile");
  await page.setViewportSize({ width: 1440, height: 900 });
  await inspection.check();
  await confirm.click();
  const receipt = page.getByRole("region", { name: "Operation status" });
  await expect(receipt).toContainText("Refund confirmed");
  await expect(receipt).toContainText("INR 237.49");
  expect(
    await (
      await request.get(backend + "/api/refunds?order_id=ORD-0004")
    ).json(),
  ).toHaveLength(1);
  await shot("receipt");

  await receipt.getByRole("button", { name: "View ledger" }).click();
  const ledger = page.getByRole("dialog", { name: "Ledger" });
  await expect(ledger).toHaveAccessibleDescription(
    "Review orders, refund activity and verified transaction records.",
  );
  await expect(ledger.locator("details[open]")).toBeVisible();
  await expect(ledger.getByRole("table")).toContainText("INR 237.49");
  await shot("ledger");
  for (const [width, height] of [
    [768, 1024],
    [390, 844],
    [360, 800],
  ]) {
    await page.setViewportSize({ width, height });
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    await expect(ledger.getByRole("table")).toBeVisible();
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await shot("ledger-mobile");
});
