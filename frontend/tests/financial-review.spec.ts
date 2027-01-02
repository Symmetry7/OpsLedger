import { mkdirSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

const backend = process.env.OPSLEDGER_TEST_API ?? "http://127.0.0.1:8010";

async function say(page: Page, message: string) {
  await page.locator("#ticket-input").fill(message);
  await page.getByRole("button", { name: "Send ticket message" }).click();
  await expect(page.locator(".chat")).toHaveAttribute("aria-busy", "false", {
    timeout: 40000,
  });
}

test.beforeEach(async ({ page, request }, info) => {
  if (process.env.TEST_DATABASE_URL) info.setTimeout(360000);
  expect(
    (await request.post(backend + "/__test/reset", { timeout: 120000 })).ok(),
  ).toBeTruthy();
  await page.clock.setFixedTime(new Date("2026-12-31T10:00:00Z"));
  await page.goto("/");
  await expect(page.locator("#ticket-input")).toBeEnabled();
});

test("read-only quote offers one exact review action and leaves inspection unchecked", async ({
  page,
  request,
}) => {
  await say(page, "Track ORD-0004");
  await say(page, "Can I return it? It is unused.");
  const review = page.getByRole("button", { name: "Review INR 237.49 refund" });
  await expect(review).toBeVisible();
  await review.click();
  const dialog = page.getByRole("dialog", { name: "Confirm refund" });
  await expect(dialog.getByRole("checkbox")).not.toBeChecked();
  await dialog.press("Escape");
  await expect(review).toBeFocused();
  expect(
    await (
      await request.get(backend + "/api/refunds?order_id=ORD-0004")
    ).json(),
  ).toHaveLength(0);
});

test("a failed supplementary refresh cannot hide a committed receipt", async ({
  page,
  request,
}) => {
  await say(page, "Can I return an unused item from my order?");
  await say(page, "ord 0004");
  await say(page, "Review the refund.");
  const dialog = page.getByRole("dialog", { name: "Confirm refund" });
  await dialog.getByRole("checkbox").check();
  let settled = false;
  await page.route("**/api/refund-executions", async (route) => {
    const response = await route.fetch();
    settled = response.ok();
    await route.fulfill({ response });
  });
  await page.route("**/api/conversations/*", (route) => {
    if (settled && route.request().method() === "GET") return route.abort();
    return route.continue();
  });
  await dialog
    .getByRole("button", { name: "Confirm INR 237.49 refund" })
    .click();
  const refunds = await (
    await request.get(backend + "/api/refunds?order_id=ORD-0004")
  ).json();
  await expect
    .poll(
      async () =>
        (
          await (
            await request.get(backend + "/api/refunds?order_id=ORD-0004")
          ).json()
        ).length,
    )
    .toBe(1);
  await expect(page.getByRole("button", { name: "View ledger" })).toBeVisible();
  await expect(page.locator(".chat")).not.toContainText("interrupted response");
  expect(refunds.length).toBeLessThanOrEqual(1);
});

test("lost approval response resumes the approved proposal without confirming again", async ({
  page,
  request,
}) => {
  await say(page, "Track ORD-0004");
  await say(page, "Can I return it? It is unused.");
  await page.getByRole("button", { name: "Review INR 237.49 refund" }).click();
  const modal = page.getByRole("dialog", { name: "Confirm refund" });
  await modal.getByRole("checkbox").check();
  let approvals = 0;
  await page.route("**/api/approvals/*/approve", async (route) => {
    approvals++;
    expect((await route.fetch()).ok()).toBeTruthy();
    await route.abort();
  });
  await modal
    .getByRole("button", { name: "Confirm INR 237.49 refund" })
    .click();
  await expect(page.getByRole("button", { name: "View ledger" })).toBeVisible();
  const row = await (
    await request.get(backend + "/__test/financial/ORD-0004")
  ).json();
  expect(approvals).toBe(1);
  expect(row.committed_payments).toBe(1);
  expect(row.payment_attempts).toBe(1);
});

test("Ledger handoff uses the same review and explicit rejection makes no payment", async ({
  page,
  request,
}) => {
  await page.getByRole("button", { name: "Ledger", exact: true }).click();
  const ledger = page.getByRole("dialog", { name: "Ledger" });
  await ledger
    .getByRole("searchbox", { name: "Search orders" })
    .fill("ORD-0004");
  await ledger.getByRole("button", { name: "ORD-0004", exact: true }).click();
  await ledger.getByLabel("Condition").selectOption("unused");
  await ledger.getByRole("button", { name: "Check eligibility" }).click();
  await ledger
    .getByRole("button", { name: "Review INR 237.49 refund" })
    .click();
  const modal = page.getByRole("dialog", { name: "Confirm refund" });
  await expect(modal.getByRole("checkbox")).not.toBeChecked();
  await modal.getByRole("button", { name: "Reject", exact: true }).click();
  await expect(modal).toHaveCount(0);
  const row = await (
    await request.get(backend + "/__test/financial/ORD-0004")
  ).json();
  expect(row.links[0].approval).toBe("rejected");
  expect(row.committed_payments).toBe(0);
  expect(row.refunds).toHaveLength(0);
});

test("PostgreSQL receipt agrees across real payment, ticket, ledger and restart", async ({
  page,
  browser,
  request,
}) => {
  test.skip(
    !process.env.TEST_DATABASE_URL,
    "Requires an explicitly configured isolated PostgreSQL database",
  );
  const screenshots = "../tmp/part2-screenshots";
  mkdirSync(screenshots, { recursive: true });
  const dimensions = [
    [1440, 810],
    [1440, 900],
    [1366, 768],
    [1920, 1080],
    [390, 844],
  ];
  await page.setViewportSize({ width: 1440, height: 810 });
  await page.screenshot({
    path: screenshots + "/home-1440x810.png",
    animations: "disabled",
  });

  // A separately scoped first-contact order proves the path is not tied to ORD-0004.
  await say(page, "Track ORD-0002");
  await say(page, "Can I return it? It is unused.");
  await page
    .getByRole("button", { name: /^Review .* refund$/ })
    .click({ timeout: 30000 });
  const first = page.getByRole("dialog", { name: "Confirm refund" });
  await first.getByRole("checkbox").check();
  await first.getByRole("button", { name: /^Confirm .* refund$/ }).click();
  await expect(page.getByRole("button", { name: "View ledger" })).toBeVisible({
    timeout: 30000,
  });
  expect(
    (await (await request.get(backend + "/__test/financial/ORD-0002")).json())
      .committed_payments,
  ).toBe(1);

  const otherPage = await browser.newPage({
    viewport: { width: 1440, height: 810 },
    storageState: { cookies: [], origins: [] },
  });
  try {
    await otherPage.clock.setFixedTime(new Date("2026-12-31T10:00:00Z"));
    await otherPage.goto("/", { waitUntil: "domcontentloaded" });
    // This independent reviewer has a fresh storage context, unlike the main fixture.
    await otherPage
      .getByRole("dialog", { name: "Meet OpsLedger." })
      .getByRole("button", { name: "Start exploring" })
      .click({ timeout: 10000 });
    await say(otherPage, "Can I return an unused item from my order?");
    await say(otherPage, "ord 0004");
    await otherPage
      .getByRole("button", { name: "Review INR 237.49 refund" })
      .click({ timeout: 30000 });
    const approval = otherPage.getByRole("dialog", { name: "Confirm refund" });
    for (const [width, height] of dimensions) {
      await otherPage.setViewportSize({ width, height });
      await expect(
        approval.getByRole("button", { name: "Confirm INR 237.49 refund" }),
      ).toBeVisible();
      expect(
        await otherPage.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      ).toBeTruthy();
      await otherPage.screenshot({
        path: screenshots + "/approval-" + width + "x" + height + ".png",
        animations: "disabled",
      });
    }
    await otherPage.setViewportSize({ width: 1440, height: 810 });
    await approval.getByRole("checkbox").check();
    let requests = 0;
    let identity = "";
    let operation = "";
    let refundId = "";
    await otherPage.route("**/api/refund-executions", async (route) => {
      requests++;
      const post = route.request().postDataJSON();
      operation = post.approved_operation_id;
      identity = (await route.request().allHeaders()).authorization;
      const firstResponse = await route.fetch();
      const firstBody = await firstResponse.json();
      refundId = firstBody.receipt.refund_id;
      const replay = await route.fetch();
      expect((await replay.json()).receipt.refund_id).toBe(refundId);
      await route.fulfill({ response: firstResponse });
    });
    await approval
      .getByRole("button", { name: "Confirm INR 237.49 refund" })
      .evaluate((button: HTMLButtonElement) => {
        button.click();
        button.click();
      });
    const view = otherPage.getByRole("button", { name: "View ledger" });
    await expect(view).toBeVisible({ timeout: 30000 });
    expect(requests).toBe(1);
    const read = { headers: { Authorization: identity } };
    const json = async (path: string) => {
      const result = await request.get(backend + path, read);
      expect(result.ok()).toBeTruthy();
      return result.json();
    };
    const db = await json("/__test/financial/ORD-0004");
    expect(db.database).toBe("postgresql");
    expect(db.refunds).toEqual([{ refund_id: refundId, amount_minor: 23749 }]);
    expect(db.payment_attempts).toBe(1);
    expect(db.committed_payments).toBe(1);
    expect(db.links).toEqual([
      {
        operation_id: operation,
        approval: "approved",
        idempotency: "completed",
        revisions: 1,
      },
    ]);
    expect(db.unique.operations).toContainEqual(["order_id", "kind"]);
    expect(db.unique.pending_approvals).toContainEqual(["operation_id"]);
    expect(db.unique.refund_proposals).toContainEqual([
      "operation_id",
      "revision",
    ]);
    expect(db.unique.refunds).toContainEqual(["order_id"]);
    expect((await json("/api/refunds?order_id=ORD-0004"))[0].id).toBe(refundId);
    expect(
      (await json("/api/ui/refund-ledger?refund_id=" + refundId))[0]
        .amount_minor,
    ).toBe(23749);
    expect(
      (await json("/api/operations/" + operation)).outcome.receipt.refund_id,
    ).toBe(refundId);
    await expect(
      otherPage.getByRole("region", { name: "Operation status" }),
    ).toContainText(refundId);
    await otherPage.screenshot({
      path: screenshots + "/receipt-1440x810.png",
      animations: "disabled",
    });
    let rejectLedger = true;
    await otherPage.route(/\/api\/ui\/refund-ledger\?/, (route) =>
      rejectLedger ? route.abort() : route.continue(),
    );
    await view.click();
    const ledger = otherPage.getByRole("dialog", { name: "Ledger" });
    await expect(ledger).toContainText("Refund confirmed. Refresh ledger.", {
      timeout: 30000,
    });
    rejectLedger = false;
    await ledger
      .getByRole("button", { name: "Refresh ledger", exact: true })
      .click();
    await expect(ledger.locator("details[open]")).toContainText(refundId);
    await otherPage.screenshot({
      path: screenshots + "/ledger-1440x810.png",
      animations: "disabled",
    });
    await ledger.getByRole("button", { name: "Back to ticket" }).click();
    if (process.env.OPSLEDGER_TEST_RESTART_SIGNAL) {
      const before = await json("/__test/worker");
      expect(
        (await request.post(backend + "/__test/restart")).ok(),
      ).toBeTruthy();
      await expect
        .poll(
          async () => {
            try {
              const response = await request.get(backend + "/__test/worker", {
                timeout: 3000,
              });
              return response.ok() ? (await response.json()).pid : before.pid;
            } catch {
              return before.pid;
            }
          },
          { timeout: 60000 },
        )
        .not.toBe(before.pid);
      expect(
        (await json("/api/operations/" + operation)).outcome.receipt.refund_id,
      ).toBe(refundId);
    } else {
      expect(
        (await request.post(backend + "/__test/restart")).ok(),
      ).toBeTruthy();
    }
    await otherPage.reload();
    await expect(
      otherPage.getByRole("region", { name: "Operation status" }),
    ).toContainText(refundId, { timeout: 30000 });
    expect((await json("/__test/financial/ORD-0004")).committed_payments).toBe(
      1,
    );
  } finally {
    await otherPage.close();
  }
});

test("an older conversation projection cannot replace the newly bound review", async ({
  page,
  request,
}) => {
  await say(page, "Track ORD-0004");
  await say(page, "Can I return it? It is unused.");
  await expect(
    page.getByRole("button", { name: "Review INR 237.49 refund" }),
  ).toBeVisible();
  let opened = false;
  await page.route("**/api/conversations/*/refund-review", async (route) => {
    if (route.request().method() !== "POST") return route.continue();
    const response = await route.fetch();
    opened = response.ok();
    await route.fulfill({ response });
  });
  await page.route("**/api/conversations/*?limit=100", async (route) => {
    if (!opened || route.request().method() !== "GET") return route.continue();
    const response = await route.fetch();
    await route.fulfill({
      response,
      json: { ...(await response.json()), current_proposal: null },
    });
  });
  await page.getByRole("button", { name: "Review INR 237.49 refund" }).click();
  const dialog = page.getByRole("dialog", { name: "Confirm refund" });
  await expect(dialog).toContainText("ORD-0004");
  await expect(dialog.getByRole("checkbox")).not.toBeChecked();
  await dialog.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Review INR 237.49 refund" }),
  ).toBeVisible();
  const row = await (
    await request.get(backend + "/__test/financial/ORD-0004")
  ).json();
  expect(row.links).toHaveLength(1);
  expect(row.links[0].revisions).toBe(1);
  expect(row.committed_payments).toBe(0);
});

test("reference layout screenshot sweep at five supported sizes", async ({
  page,
}) => {
  const screenshots = "../tmp/part2-layout";
  mkdirSync(screenshots, { recursive: true });
  await page.setViewportSize({ width: 1440, height: 810 });
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: screenshots + "/home-1440x810.png" });
  await say(page, "Track ORD-0004");
  await expect(
    page.getByRole("region", { name: "Verified order" }),
  ).toBeVisible();
  await page.screenshot({ path: screenshots + "/ticket-1440x810.png" });
  await say(page, "Can I return it? It is unused.");
  const review = page.getByRole("button", { name: "Review INR 237.49 refund" });
  await expect(review).toBeVisible();
  await review.click();
  const modal = page.getByRole("dialog", { name: "Confirm refund" });
  for (const [width, height] of [
    [1440, 810],
    [1440, 900],
    [1366, 768],
    [1920, 1080],
    [390, 844],
  ]) {
    await page.setViewportSize({ width, height });
    await expect(modal).toBeVisible();
    await expect(
      modal.getByRole("button", { name: "Confirm INR 237.49 refund" }),
    ).toBeInViewport();
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBeTruthy();
    await page.screenshot({
      path: screenshots + "/approval-" + width + "x" + height + ".png",
    });
  }
  await modal.getByRole("checkbox").check();
  await modal
    .getByRole("button", { name: "Confirm INR 237.49 refund" })
    .click();
  const receipt = page.getByRole("button", { name: "View ledger" });
  await expect(receipt).toBeVisible();
  await receipt.click();
  await expect(
    page.getByRole("dialog", { name: "Ledger" }).locator("details[open]"),
  ).toBeVisible();
  await page.screenshot({ path: screenshots + "/ledger-390x844.png" });
  await page.setViewportSize({ width: 1440, height: 810 });
  await page.screenshot({ path: screenshots + "/ledger-1440x810.png" });
});

test("an interrupted approval and an interrupted execution cannot create duplicate payments", async ({
  page,
  request,
}) => {
  await say(page, "Can I return an unused item from my order?");
  await say(page, "ord 0004");
  await page.getByRole("button", { name: "Review INR 237.49 refund" }).click();
  const dialog = page.getByRole("dialog", { name: "Confirm refund" });
  await dialog.getByRole("checkbox").check();
  const approve = "**/api/approvals/*/approve";
  await page.route(approve, (route) => route.abort());
  await dialog
    .getByRole("button", { name: "Confirm INR 237.49 refund" })
    .click();
  await expect(dialog.getByRole("alert")).toContainText(
    "Approval was not confirmed",
  );
  const inspect = async () =>
    (await request.get(backend + "/__test/financial/ORD-0004")).json();
  const unapproved = await inspect();
  expect(unapproved.links[0].approval).toBe("pending");
  expect(unapproved.committed_payments).toBe(0);

  await page.unroute(approve);
  let original = 0;
  let resumes = 0;
  await page.route("**/api/refund-executions", (route) => {
    original++;
    return route.abort();
  });
  await page.route("**/api/operations/*/resume", (route) => {
    resumes++;
    return route.continue();
  });
  await dialog
    .getByRole("button", { name: "Confirm INR 237.49 refund" })
    .click();
  await expect(page.getByRole("button", { name: "View ledger" })).toBeVisible();
  const settled = await inspect();
  expect(original).toBe(1);
  expect(resumes).toBe(1);
  expect(settled.links[0].operation_id).toBe(unapproved.links[0].operation_id);
  expect(settled.committed_payments).toBe(1);
  expect(settled.payment_attempts).toBe(1);
});
