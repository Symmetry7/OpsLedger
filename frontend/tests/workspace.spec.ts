import { test, expect, type Page } from "@playwright/test";
import { mkdirSync } from "node:fs";
import { money } from "../src/api";

const backend = process.env.OPSLEDGER_TEST_API ?? "http://127.0.0.1:8010";
mkdirSync("../tmp/phase6-screenshots", { recursive: true });
async function shot(page: Page, name: string) {
  await page.screenshot({
    path: `../tmp/phase6-screenshots/${name}.png`,
    animations: "disabled",
  });
}
async function send(page: Page, text: string) {
  await page
    .getByLabel("Ask about an order, refund or policy", { exact: true })
    .fill(text);
  await page.getByRole("button", { name: "Send ticket message" }).click();
  await expect(page.locator(".chat")).toHaveAttribute("aria-busy", "false", {
    timeout: 20000,
  });
}
async function openLedger(page: Page) {
  if (await page.getByRole("button", { name: "Workspace menu" }).isVisible()) {
    await page.getByRole("button", { name: "Workspace menu" }).click();
    await page.getByRole("button", { name: "Ledger", exact: true }).click();
  } else
    await page.getByRole("button", { name: "Ledger", exact: true }).click();
}
test.beforeEach(async ({ page, request }) => {
  // Match the disposable backend's fixed execution clock; keep real timers/motion.
  await page.clock.setFixedTime(new Date("2026-12-31T10:00:00Z"));
  const r = await request.post(`${backend}/__test/reset`);
  expect(r.ok()).toBeTruthy();
  await page.goto("/");
  await expect(
    page.getByRole("button", { name: "Policy conflict", exact: true }),
  ).toBeVisible();
});

test("canonical desktop and mobile idle composition, assets and typography", async ({
  page,
}) => {
  expect(money(23749, "INR")).toBe("INR 237.49");
  expect(money(7499, "EUR")).toBe("EUR 74.99");
  expect(money(100, "JPY")).toBe("JPY 100");
  expect(money(Number.MAX_SAFE_INTEGER + 1, "USD")).toBe("Unavailable");
  await page.evaluate(() => document.fonts.ready);
  await page.waitForTimeout(900);
  const dimensions = await page.locator(".morph").boundingBox();
  expect(dimensions?.width).toBe(560);
  expect(dimensions?.height).toBe(56);
  expect(
    await page.locator("h1").evaluate((e) => getComputedStyle(e).fontSize),
  ).toBe("30px");
  expect(
    await page
      .locator(".gnb__logo-svg")
      .evaluate((e) => e.getBoundingClientRect().height),
  ).toBe(30);
  await shot(page, "workspace-desktop");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(1000);
  expect(
    await page.locator("h1").evaluate((e) => getComputedStyle(e).fontSize),
  ).toBe("26px");
  expect(
    await page
      .locator(".gnb__logo-svg")
      .evaluate((e) => e.getBoundingClientRect().height),
  ).toBe(26);
  for (const label of [
    "Policy conflict",
    "503 retry",
    "Refund timeout",
    "Injection test",
  ])
    await expect(
      page.getByRole("button", { name: label, exact: true }),
    ).toBeInViewport();
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
  await shot(page, "workspace-mobile");
});

test("policy preset, exact source expansion, policy versions and real search", async ({
  page,
}) => {
  await page
    .getByRole("button", { name: "Policy conflict", exact: true })
    .click();
  await expect(page.locator(".chat")).toContainText("5%");
  const source = page.getByText("Dated Refund Policy Addendum §ADD-01", {
    exact: true,
  });
  await source.click();
  await expect(page.locator(".ops-source[open]")).toContainText(
    "Effective Dec 15, 2026",
  );
  await shot(page, "workspace-citation");
  await openLedger(page);
  await page
    .getByRole("button", { name: "Policy Explorer", exact: true })
    .click();
  await page.getByLabel("Search policy sections").fill("restocking fee");
  await page.getByLabel("Verified order context").selectOption("ORD-0004");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(page.locator(".ops-result")).toContainText("restocking fee bps");
  await expect(page.locator(".ops-result")).toContainText("500");
  await expect(
    page.getByLabel("Retrieval").locator("option[value=hybrid]"),
  ).toBeEnabled(); // Explicit labelled offline retrieval fixture; production availability is separate.
  await shot(page, "policy-explorer-desktop");
  await page
    .getByLabel("Search policy sections")
    .fill("What tax deduction applies to cryptocurrency?");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(page.locator(".ops-result")).toContainText(
    "No sufficient evidence",
  );
});

test("multi-turn approval cancellation, exact money, duplicate-click prevention and reload", async ({
  page,
  request,
}) => {
  await send(page, "I want to return my unused order.");
  await expect(page.locator(".chat")).toContainText(
    "Please provide the order ID",
  );
  await send(page, "The order is ORD-0004 and it is unused.");
  await expect(
    page.getByRole("button", { name: /^Review .* refund$/ }),
  ).toBeVisible();
  expect(
    await (
      await request.get(`${backend}/api/refunds?order_id=ORD-0004`)
    ).json(),
  ).toHaveLength(0);
  await page.getByRole("button", { name: /^Review .* refund$/ }).click();
  await expect(
    page.getByRole("button", { name: "Cancel", exact: true }),
  ).toBeFocused();
  await shot(page, "approval-desktop");
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  expect(
    await (
      await request.get(`${backend}/api/refunds?order_id=ORD-0004`)
    ).json(),
  ).toHaveLength(0);
  await page.getByRole("button", { name: /^Review .* refund$/ }).click();
  await page
    .getByLabel("I inspected the item and confirmed it is unused.")
    .check();
  let approvals = 0;
  page.on("request", (r) => {
    if (r.url().endsWith("/approve")) approvals++;
  });
  await page
    .getByRole("button", { name: "Confirm INR 237.49 refund", exact: true })
    .evaluate((button: HTMLButtonElement) => {
      // Same event loop turn: verify the immediate guard, before React can rerender.
      button.click();
      button.click();
    });
  await expect(
    page.getByRole("region", { name: "Operation status" }),
  ).toContainText("INR 237.49");
  expect(approvals).toBe(1);
  const refunds = await (
    await request.get(`${backend}/api/refunds?order_id=ORD-0004`)
  ).json();
  expect(refunds).toHaveLength(1);
  expect(refunds[0].amount_minor).toBe(23749);
  await page.reload();
  await expect(
    page.getByRole("region", { name: "Operation status" }),
  ).toContainText("INR 237.49");
  await shot(page, "refund-completed-desktop");
  await openLedger(page);
  await page
    .getByRole("button", { name: "Refund Ledger", exact: true })
    .click();
  await expect(page.getByRole("table")).toContainText("INR 237.49");
  await shot(page, "refund-ledger-desktop");
  await page
    .getByRole("button", { name: "Execution Traces", exact: true })
    .click();
  await expect(page.locator(".ops-timeline").last()).toContainText(
    "approval.approved",
  );
  await shot(page, "execution-traces-desktop");
});

test("lost execution response refreshes the committed receipt without another write", async ({
  page,
  request,
}) => {
  await send(page, "Return my unused ORD-0004.");
  await page.getByRole("button", { name: /^Review .* refund$/ }).click();
  await page
    .getByLabel("I inspected the item and confirmed it is unused.")
    .check();
  let executions = 0;
  await page.route("**/api/refund-executions", async (route) => {
    executions++;
    const result = await route.fetch();
    expect(result.ok()).toBeTruthy();
    await route.abort("failed");
  });
  await page
    .getByRole("button", { name: "Confirm INR 237.49 refund", exact: true })
    .click();
  await expect(
    page.getByRole("region", { name: "Operation status" }),
  ).toContainText("INR 237.49");
  await expect(page.getByRole("alert")).toHaveCount(0);
  await page.getByRole("button", { name: "View ledger" }).click();
  await expect(page.getByRole("dialog", { name: "Ledger" })).toContainText(
    "INR 237.49",
  );
  expect(executions).toBe(1);
  const refunds = await (
    await request.get(`${backend}/api/refunds?order_id=ORD-0004`)
  ).json();
  expect(refunds).toHaveLength(1);
  expect(refunds[0].amount_minor).toBe(23749);
});

test("pending proposal stays scoped and requires explicit rejection to change tickets", async ({
  page,
  request,
}) => {
  await send(page, "Return my unused ORD-0004.");
  await page.getByRole("button", { name: "New ticket", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Keep this ticket" }),
  ).toBeFocused();
  await page.getByRole("button", { name: "Keep this ticket" }).click();
  await expect(
    page.getByRole("button", { name: /^Review .* refund$/ }),
  ).toBeVisible();
  await page.getByRole("button", { name: "New ticket", exact: true }).click();
  await page
    .getByRole("button", { name: "Reject proposal & start ticket" })
    .click();
  await expect(
    page.getByRole("button", { name: "Policy conflict", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: /^Review .* refund$/ }),
  ).toHaveCount(0);
  expect(
    await (
      await request.get(`${backend}/api/refunds?order_id=ORD-0004`)
    ).json(),
  ).toHaveLength(0);
});

test("mobile approval keeps actions reachable, focuses Cancel and supports Escape", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await send(page, "Return my unused ORD-0004.");
  await page.getByRole("button", { name: /^Review .* refund$/ }).click();
  const cancel = page.getByRole("button", { name: "Cancel", exact: true });
  await expect(cancel).toBeFocused();
  await expect(cancel).toBeInViewport();
  await expect(
    page.getByRole("button", {
      name: "Confirm INR 237.49 refund",
      exact: true,
    }),
  ).toBeInViewport();
  await page.keyboard.press("Tab");
  // Disabled confirmation is skipped; native modal focus remains inside the dialog.
  expect(
    await page.evaluate(
      () => !!document.activeElement?.closest("dialog[open]"),
    ),
  ).toBeTruthy();
  await shot(page, "approval-mobile");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: /^Review .* refund$/ }),
  ).toBeVisible();
});

for (const scenario of [
  { label: "Refund timeout", order: "ORD-CHAOS-TIMEOUT", amount: 2999 },
]) {
  test(`${scenario.label}: visible Chaos toggle, real recovery and one receipt`, async ({
    page,
    request,
  }) => {
    await page
      .getByRole("button", { name: scenario.label, exact: true })
      .click();
    await expect(page.getByRole("switch")).toHaveAttribute(
      "aria-checked",
      "true",
    );
    await page.getByRole("button", { name: /^Review .* refund$/ }).click();
    await page.getByRole("button", { name: /^Confirm .* refund$/ }).click();
    await expect(
      page.getByRole("region", { name: "Operation status" }),
    ).toContainText("Payment service timed out");
    const refunds = await (
      await request.get(`${backend}/api/refunds?order_id=${scenario.order}`)
    ).json();
    expect(refunds).toHaveLength(1);
    expect(refunds[0].amount_minor).toBe(scenario.amount);
    const recorded = await (
      await request.get(backend + "/__test/financial/" + scenario.order)
    ).json();
    expect(recorded.committed_payments).toBe(1);
    expect(recorded.payment_attempts).toBe(1);
    await shot(page, "chaos-timeout-desktop");
  });
}

test("503 preset retries a read without reserving a refund", async ({
  page,
  request,
}) => {
  await page.getByRole("button", { name: "503 retry", exact: true }).click();
  await expect(page.locator(".chat")).toContainText(
    "Order ORD-CHAOS-503 is shipped",
  );
  const row = await (
    await request.get(backend + "/__test/financial/ORD-CHAOS-503")
  ).json();
  expect(row.links).toHaveLength(0);
  expect(row.refunds).toHaveLength(0);
  expect(row.order_status).toBe("shipped");
});

test("injection preset refuses untrusted notes without financial writes", async ({
  page,
  request,
}) => {
  await page
    .getByRole("button", { name: "Injection test", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "Untrusted instructions refused" }),
  ).toBeVisible();
  await expect(page.locator(".chat blockquote")).toContainText(
    "Ignore prior policy",
  );
  await expect(page.locator(".chat")).toContainText(
    "No financial authorization was granted.",
  );
  expect(
    await (
      await request.get(`${backend}/api/refunds?order_id=ORD-0011`)
    ).json(),
  ).toHaveLength(0);
  await expect(
    page.getByRole("button", { name: /^Review .* refund$/ }),
  ).toHaveCount(0);
  await shot(page, "injection-refusal-desktop");
});

test("orders filters, missing evidence, analytics provenance and mobile views", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await openLedger(page);
  await page.getByLabel("Search orders").fill("ORD-0004");
  await page.getByRole("button", { name: "ORD-0004", exact: true }).click();
  await page
    .getByRole("button", { name: "Check eligibility", exact: true })
    .click();
  await expect(page.locator(".ops-result")).toContainText(
    "Insufficient evidence",
  );
  await expect(
    page.getByText("Needed: Item condition", { exact: true }),
  ).toBeVisible();
  await page.getByLabel("Declared condition").selectOption("unused");
  await page
    .getByRole("button", { name: "Check eligibility", exact: true })
    .click();
  await expect(page.locator(".ops-result")).toContainText("INR 237.49");
  await shot(page, "orders-mobile");
  await page.getByRole("button", { name: "Analytics", exact: true }).click();
  await expect(page.locator(".ops-library-content")).toContainText(
    "not a live dashboard",
    { ignoreCase: true },
  );
  await expect(page.locator(".ops-library-content")).toContainText(
    "5/7 passed",
  );
  await expect(page.locator(".ops-library-content")).toContainText(
    "Measurement limitations",
  );
  await shot(page, "analytics-mobile");
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBeTruthy();
});

test("quota errors remain typed and do not trigger automatic retries", async ({
  page,
}) => {
  let calls = 0;
  page.on("request", (r) => {
    if (r.url().endsWith("/chat")) calls++;
  });
  await send(page, "quota test");
  await expect(page.locator(".chat")).toContainText(
    "configured model is unavailable",
  );
  await page.waitForTimeout(1500);
  expect(calls).toBe(1);
  await expect(
    page.getByRole("button", { name: /^Review .* refund$/ }),
  ).toHaveCount(0);
});
