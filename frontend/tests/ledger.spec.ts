import { test, expect, type Page } from "@playwright/test";
import { mkdirSync } from "node:fs";

async function ledger(page: Page) {
  if (await page.getByRole("button", { name: "Workspace menu" }).isVisible()) {
    await page.getByRole("button", { name: "Workspace menu" }).click();
    await page.getByRole("button", { name: "Ledger", exact: true }).click();
  } else
    await page.getByRole("button", { name: "Ledger", exact: true }).click();
}
test.beforeEach(async ({ page, request }) => {
  await page.clock.setFixedTime(new Date("2026-12-31T10:00:00Z"));
  await request.post(
    (process.env.OPSLEDGER_TEST_API ?? "http://127.0.0.1:8010") +
      "/__test/reset",
  );
  await page.goto("/");
  await expect(
    page.getByRole("button", { name: "Policy conflict", exact: true }),
  ).toBeVisible();
});

for (const [width, height] of [
  [1920, 1080],
  [1440, 900],
  [1366, 768],
  [390, 844],
]) {
  test(`Ledger photography, details and layout at ${width}x${height}`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height });
    await ledger(page);
    await expect(
      page.getByRole("heading", { name: "Order Ledger" }),
    ).toBeVisible();
    await page.getByLabel("Search orders", { exact: true }).fill("ORD0009");
    await expect(page.locator(".ops-product-table tbody tr")).toHaveCount(1);
    const photo = page.locator(".ops-product-table img");
    await expect(photo).toHaveAttribute("src", "/products/keyboard.webp");
    await expect
      .poll(() => photo.evaluate((el: HTMLImageElement) => el.naturalWidth))
      .toBe(384);
    await page.getByRole("button", { name: "ORD-0009", exact: true }).focus();
    await page.keyboard.press("Enter");
    await expect(page.locator(".ops-detail")).toContainText(
      "Mechanical keyboard",
    );
    await expect(page.locator(".ops-detail")).toContainText("ORD-0009");
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
    const dialog = page.getByRole("dialog");
    expect(
      await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth + 1),
    ).toBeTruthy();
    mkdirSync("../tmp/upgrade-screenshots", { recursive: true });
    await page.screenshot({
      path: `../tmp/upgrade-screenshots/ledger-${width}x${height}.png`,
      animations: "disabled",
    });
  });
}

test("Product image failure has an accessible fallback and retrieval has only two modes", async ({
  page,
}) => {
  await page.route("**/products/*.webp", (route) => route.abort());
  await ledger(page);
  await expect(
    page
      .getByRole("img", { name: "Mechanical keyboard · image unavailable" })
      .first(),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Policy Explorer", exact: true })
    .click();
  await expect(
    page
      .getByRole("combobox", { name: "Retrieval", exact: true })
      .locator("option"),
  ).toHaveText(["Vector Search", "Hybrid RRF"]);
  await page.getByRole("button", { name: "Analytics", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "PostHog", exact: true }),
  ).toHaveCount(0);
});

test("Switching a demo account requires a new explicitly confirmed session", async ({
  page,
}) => {
  const composer = page.getByLabel("Ask about an order, refund or policy", {
    exact: true,
  });
  await composer.fill("Track ORD0004");
  await page.getByRole("button", { name: "Send ticket message" }).click();
  await expect(page.locator(".chat")).toHaveAttribute("aria-busy", "false");
  const original = await page.evaluate(
    () => JSON.parse(sessionStorage.getItem("opsledger.session")!).session_id,
  );
  await composer.fill("Track ORD0009");
  await page.getByRole("button", { name: "Send ticket message" }).click();
  await expect(
    page.getByRole("heading", { name: "Start another ticket?" }),
  ).toBeVisible();
  expect(
    await page.evaluate(
      () => JSON.parse(sessionStorage.getItem("opsledger.session")!).session_id,
    ),
  ).toBe(original);
  await page
    .getByRole("button", { name: "Confirm & start ticket", exact: true })
    .click();
  await expect(page.locator(".chat")).toContainText(
    "Order ORD-0009 is cancelled",
  );
  expect(
    await page.evaluate(
      () => JSON.parse(sessionStorage.getItem("opsledger.session")!).session_id,
    ),
  ).not.toBe(original);
});

test("Unavailable infrastructure disables both retrieval modes honestly", async ({
  page,
}) => {
  await page.route("**/api/ui/metadata", async (route) => {
    const response = await route.fetch();
    await route.fulfill({
      response,
      json: { ...(await response.json()), retrieval_modes: [] },
    });
  });
  await page.reload();
  await ledger(page);
  await page
    .getByRole("button", { name: "Policy Explorer", exact: true })
    .click();
  await expect(page.locator("option[value=vector]")).toBeDisabled();
  await expect(page.locator("option[value=hybrid]")).toBeDisabled();
  await expect(
    page.getByText("Policy search is unavailable.", { exact: false }),
  ).toBeVisible();
  await page
    .getByLabel("Search policy sections", { exact: true })
    .fill("restocking fee");
  await expect(
    page.getByRole("button", { name: "Search", exact: true }),
  ).toBeDisabled();
});
