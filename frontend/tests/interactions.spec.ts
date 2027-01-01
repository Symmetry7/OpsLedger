import { test, expect, type Page } from "@playwright/test";

const input = (page: Page) =>
  page.getByLabel("Ask about an order, refund or policy", { exact: true });
async function send(page: Page, message: string) {
  await input(page).fill(message);
  await page.getByRole("button", { name: "Send ticket message" }).click();
  await expect(page.locator(".chat")).toHaveAttribute("aria-busy", "false", {
    timeout: 20000,
  });
}
test.beforeEach(async ({ page, request }) => {
  // Match the disposable backend's fixed execution clock; keep real timers/motion.
  await page.clock.setFixedTime(new Date("2026-12-31T10:00:00Z"));
  expect(
    (
      await request.post(
        (process.env.OPSLEDGER_TEST_API ?? "http://127.0.0.1:8010") +
          "/__test/reset",
      )
    ).ok(),
  ).toBeTruthy();
  await page.goto("/");
  await expect(
    page.getByRole("button", { name: "Policy conflict", exact: true }),
  ).toBeVisible();
});

test("small talk remains complete, reloadable and separate from financial actions", async ({
  page,
}) => {
  const responses: string[] = [];
  page.on("response", (r) => {
    if (r.url().endsWith("/chat")) responses.push(r.url());
  });
  await input(page).pressSequentially("Kaise ho?", { delay: 10 });
  await expect(input(page)).toHaveValue("Kaise ho?");
  expect(responses).toHaveLength(0);
  await input(page).press("Enter");
  await expect(page.locator(".ops-grounded").last()).toHaveText(
    "Main achha hoon! Aap kaise hain?",
  );
  await expect(page.locator(".chat")).toHaveAttribute("aria-busy", "false");
  expect(responses).toHaveLength(1);
  await send(page, "Thank you");
  await expect(page.locator(".ops-grounded").last()).toHaveText(
    "You're welcome! Happy to help.",
  );
  await expect(page.locator(".ops-proposal")).toHaveCount(0);
  await page.reload();
  await expect(page.locator(".ops-grounded")).toHaveCount(2);
  await expect(page.locator(".ops-grounded").last()).toHaveText(
    "You're welcome! Happy to help.",
  );
  await send(page, "Track ORD-0004");
  await expect(page.locator(".ops-grounded").last()).toContainText(
    "Order ORD-0004 is delivered.",
  );
  await expect(page.locator(".ops-grounded")).toHaveCount(3);
  await expect(page.locator(".ops-proposal")).toHaveCount(0);
});

test("thinking indicator and complete response reveal respect reduced motion", async ({
  page,
}) => {
  for (const reduced of [false, true]) {
    await page.emulateMedia({
      reducedMotion: reduced ? "reduce" : "no-preference",
    });
    let release!: () => void;
    const gate = new Promise<void>((resolve) => {
      release = resolve;
    });
    await page.route("**/chat", async (route) => {
      const response = await route.fetch();
      await gate;
      await route.fulfill({ response });
    });
    await input(page).fill("Hi");
    await page.getByRole("button", { name: "Send ticket message" }).click();
    await expect(page.locator(".ops-progress")).toBeVisible();
    const animation = await page
      .locator(".ops-progress .dots i")
      .first()
      .evaluate((el) => getComputedStyle(el).animationName);
    expect(animation === "none").toBe(reduced);
    const previous = await page.locator(".ops-grounded").count();
    release();
    await expect(page.locator(".chat")).toHaveAttribute("aria-busy", "false");
    await expect(page.locator(".ops-grounded")).toHaveCount(previous + 1);
    await expect(page.locator(".ops-grounded").last()).toHaveText(
      "Hey! How can I help you today?",
    );
    const reveal = await page
      .locator(".ops-response-enter")
      .evaluate((el) => getComputedStyle(el).animationName);
    expect(reveal).toBe(reduced ? "none" : "ops-response-reveal");
    await page.unroute("**/chat");
  }
});

test("new messages follow the bottom but do not interrupt manual scroll", async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  for (let i = 0; i < 7; i++) await send(page, "Track ORD-0004");
  const view = page.locator(".morph__view");
  await expect
    .poll(() =>
      view.evaluate((v) => v.scrollHeight - v.clientHeight - v.scrollTop),
    )
    .toBeLessThan(3);
  let release!: () => void;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route("**/chat", async (route) => {
    const response = await route.fetch();
    await gate;
    await route.fulfill({ response });
  });
  await input(page).fill("Thank you");
  await page.getByRole("button", { name: "Send ticket message" }).click();
  await expect(page.locator(".ops-progress")).toBeVisible();
  await view.hover();
  await page.mouse.wheel(0, -5000);
  await expect.poll(() => view.evaluate((v) => v.scrollTop)).toBeLessThan(3);
  release();
  await expect(page.locator(".chat")).toHaveAttribute("aria-busy", "false");
  await expect.poll(() => view.evaluate((v) => v.scrollTop)).toBeLessThan(3);
  await page.unroute("**/chat");
  await page.mouse.wheel(0, 5000);
  await expect
    .poll(() =>
      view.evaluate((v) => v.scrollHeight - v.clientHeight - v.scrollTop),
    )
    .toBeLessThan(3);
  await send(page, "Hi");
  await expect
    .poll(() =>
      view.evaluate((v) => v.scrollHeight - v.clientHeight - v.scrollTop),
    )
    .toBeLessThan(3);
});
