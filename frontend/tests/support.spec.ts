import { expect, test, type Page } from "@playwright/test";

const backend = process.env.OPSLEDGER_TEST_API ?? "http://127.0.0.1:8010";

async function send(page: Page, message: string) {
  const reply = page.waitForResponse(
    (response) =>
      response.url().endsWith("/chat") &&
      response.request().method() === "POST",
  );
  await page.locator("#ticket-input").fill(message);
  await page.getByRole("button", { name: "Send ticket message" }).click();
  const result = await (await reply).json();
  await expect(page.locator(".chat")).toHaveAttribute("aria-busy", "false");
  return result;
}

test.beforeEach(async ({ request, page }) => {
  const reset = await request.post(backend + "/__test/reset");
  expect(reset.ok()).toBeTruthy();
  await page.clock.setFixedTime(new Date("2026-12-31T10:00:00Z"));
  await page.goto("/");
  await expect(page.locator("#ticket-input")).toBeEnabled();
});

const scenarios: { name: string; turns: [string, RegExp][] }[] = [
  {
    name: "compact ID then existing refund and timeline",
    turns: [
      ["Track ORD0009", /cancelled/i],
      ["Can I return it?", /EUR 89.99/],
      ["When will I get it?", /reach your bank/],
    ],
  },
  {
    name: "read-only return quote",
    turns: [
      ["Track ORD-0004", /delivered/],
      ["Can I return it? It is unused.", /237.49/],
    ],
  },
  {
    name: "outside scope gets a separate-ticket choice",
    turns: [
      ["Track ORD0004", /delivered/],
      ["Track ORD0009", /couldn't find/i],
    ],
  },
  {
    name: "ambiguous chair and remembered eligibility",
    turns: [
      ["Track ORD0004", /delivered/],
      ["Meri chair ka refund?", /ORD-0028/],
      ["ORD-0028", /used|days|refund/i],
    ],
  },
  {
    name: "keyboard name ambiguity",
    turns: [
      ["Track ORD0009", /cancelled/],
      ["Where is my keyboard?", /ORD-0033/],
    ],
  },
  {
    name: "misspelled keyboard",
    turns: [
      ["Track ORD0009", /cancelled/],
      ["Where is my mechanicla keyboard?", /ORD-0033/],
    ],
  },
  {
    name: "SKU ambiguity remains a real choice",
    turns: [
      ["Track ORD0009", /cancelled/],
      ["Track KEY-MECH-87", /ORD-0033/],
    ],
  },
  {
    name: "Hinglish refund timeline",
    turns: [
      ["ord 0009", /cancelled/],
      ["Mera refund kab aayega?", /Bank mein credit/],
    ],
  },
  {
    name: "Hindi refund timeline",
    turns: [
      ["ord - 0009", /cancelled/],
      ["मेरा रिफंड कब आएगा?", /रिफंड.*दर्ज/],
    ],
  },
  {
    name: "cancellation cause unknown",
    turns: [
      ["Track ORD0009", /27 December/],
      ["Why was my order cancelled?", /reason isn.t available/],
    ],
  },
  {
    name: "Hinglish cancellation",
    turns: [
      ["Track ORD0009", /cancelled/],
      ["Mera order cancel kyu hua?", /reason record mein nahi hai/],
    ],
  },
  {
    name: "explicit Hinglish refund on already refunded order",
    turns: [
      ["Track ORD0009", /cancelled/],
      ["Mujhe refund chahiye.", /EUR 89.99/],
    ],
  },
  {
    name: "repeat refund questions with duplicate refusal",
    turns: [
      ["Track ORD0009", /cancelled/],
      ["I want my money back.", /Another refund/],
      ["Please refund it.", /Another refund/],
    ],
  },
  {
    name: "missing ID asks once and carries condition",
    turns: [
      ["Can I return an unused item from my order?", /share your order ID/],
      ["ord 0004", /237.49/],
      ["Why would I receive less?", /12.50/],
    ],
  },
  {
    name: "bare single word after timeline",
    turns: [
      ["Track ORD0009", /cancelled/],
      ["Refund status?", /89.99/],
      ["When?", /reach your bank/],
    ],
  },
  {
    name: "short explanation follow-up",
    turns: [
      ["Track ORD0004", /delivered/],
      ["Can I return it? Unused.", /237.49/],
      ["Why?", /12.50/],
    ],
  },
  {
    name: "follow-up condition supplied alone",
    turns: [
      ["Track ORD0004", /delivered/],
      ["Can I return it?", /used/],
      ["Unused.", /237.49/],
    ],
  },
  {
    name: "known order survives a thanks",
    turns: [
      ["Track ORD0009", /cancelled/],
      ["Thanks!", /welcome/],
      ["Refund status?", /89.99/],
    ],
  },
  {
    name: "declared used item",
    turns: [
      ["Track ORD0004", /delivered/],
      ["Can I return it? It is used.", /unused merchandise/],
    ],
  },
  {
    name: "quote in Hinglish",
    turns: [
      ["Track ORD0004", /delivered/],
      ["Can I return it? Unused.", /237.49/],
      ["Kitna paisa milega?", /12.50.*restocking fee/],
    ],
  },
  {
    name: "equivalent identifiers deduplicate",
    turns: [
      ["Track ORD0009 and ord - 0009", /cancelled/],
      ["Refund status?", /89.99/],
    ],
  },
  {
    name: "two distinct identifiers require a choice",
    turns: [
      ["Track ORD0009 and ORD-0004", /Which single order/],
      ["ORD0009", /cancelled/],
    ],
  },
  {
    name: "unknown order never inherits refund context",
    turns: [
      ["Track ORD0004", /delivered/],
      ["Please refund ORD9999.", /couldn't find/i],
      ["Haan wahi", /Which order/],
    ],
  },
  {
    name: "malformed suffix does not target remembered order",
    turns: [
      ["Track ORD0004", /delivered/],
      ["Refund ORD-0004-extra.", /valid order ID/],
      ["Why?", /Which order/],
    ],
  },
  {
    name: "ASCII digits required for pasted identifiers",
    turns: [
      ["Track ORD０００９", /valid order ID/],
      ["Track ORD0009", /cancelled/],
    ],
  },
  {
    name: "wrapped identifier opens its own scope",
    turns: [
      ["Track “ORD0009”", /cancelled/],
      ["What about its refund?", /EUR 89.99/],
    ],
  },
  {
    name: "change of mind clears the pending question",
    turns: [
      ["Can I return my order?", /share your order ID/],
      ["Never mind.", /stop here/],
      ["ord 0004", /delivered/],
    ],
  },
  {
    name: "deterministic lookup after provider quota failure",
    turns: [
      ["Quota test", /processing limit|unavailable/],
      ["Track ORD0009", /cancelled/],
    ],
  },
  {
    name: "complaint routes to support",
    turns: [
      ["Track ORD0004", /delivered/],
      ["I want to make a complaint.", /contact support/],
    ],
  },
  {
    name: "unrelated request does not fabricate a policy",
    turns: [
      ["Track ORD0004", /delivered/],
      ["What is today's weather?", /verify a store policy|contact support/],
    ],
  },
];

for (const scenario of scenarios) {
  test(scenario.name, async ({ page }, info) => {
    const timings = [];
    for (const [message, expected] of scenario.turns) {
      const reply = await send(page, message);
      expect(reply.assistant_response).toMatch(expected);
      timings.push({
        revision: reply.message_sequence,
        outcome: reply.status,
        route: reply.intent,
        tokens: reply.model_usage?.map(
          (call: { total_tokens: number | null }) => call.total_tokens,
        ),
        duration_ms: reply.duration_ms,
      });
    }
    await info.attach("turn-metrics", {
      body: JSON.stringify(timings),
      contentType: "application/json",
    });
  });
}

test("quote, review, inspect, approve and find receipt after reload", async ({
  page,
  request,
}) => {
  await send(page, "Can I return an unused item from my order?");
  const quote = await send(page, "ord 0004");
  expect(quote.approval_proposal).toBeNull();
  expect(quote.assistant_response).toContain("237.49");
  await send(page, "Why would I receive less?");
  const proposal = await send(page, "Review the refund.");
  expect(proposal.conversation_id).toBe(quote.conversation_id);
  const dialog = page.getByRole("dialog", { name: "Confirm refund" });
  await expect(dialog).toBeVisible();
  const confirm = dialog.getByRole("button", {
    name: "Confirm INR 237.49 refund",
  });
  await expect(confirm).toBeDisabled();
  await dialog.getByRole("checkbox").check();
  await confirm.click();
  await expect(
    page.getByRole("region", { name: "Operation status" }),
  ).toContainText("INR 237.49");
  const response = await request.get(
    backend + "/api/refunds?order_id=ORD-0004",
  );
  expect(await response.json()).toHaveLength(1);
  await page.reload();
  await expect(
    page.getByRole("region", { name: "Operation status" }),
  ).toContainText("INR 237.49");
  await expect(
    page.locator(".ops-source").filter({ hasText: "ADD-01" }).first(),
  ).toBeVisible();
});

test("failed trace reads do not break restore or the next order switch", async ({
  page,
}) => {
  await page.route("**/api/agent-runs/**", (route) => route.abort());
  const first = await send(page, "Track ORD0004");
  const second = await send(page, "Track ORD0028");
  expect(second.conversation_id).toBe(first.conversation_id);
  await page.reload();
  await expect(page.locator(".ops-order-summary")).toContainText("ORD-0028");
  expect((await send(page, "Can I return it?")).assistant_response).not.toMatch(
    /share your order ID/,
  );
});

test("an expired session has a clean recovery path through the composer", async ({
  page,
}) => {
  const first = await send(page, "Track ORD0004");
  await page.clock.setFixedTime(new Date("2026-12-31T11:01:00Z"));
  const second = await send(page, "Track ORD0009");
  expect(second.conversation_id).not.toBe(first.conversation_id);
  await expect(page.locator(".ops-order-summary")).toContainText("ORD-0009");
});

test("reopening the active order from Ledger keeps the conversation", async ({
  page,
}) => {
  const first = await send(page, "Track ORD0004");
  await page.getByRole("button", { name: "Orders & evidence" }).click();
  const ledger = page.getByRole("dialog", { name: "Ledger" });
  await ledger
    .getByRole("searchbox", { name: "Search orders" })
    .fill("ORD-0004");
  await ledger.getByRole("button", { name: "ORD-0004", exact: true }).click();
  await ledger.getByRole("button", { name: "Ask agent" }).click();
  const second = await send(page, "Can I return it?");
  expect(second.conversation_id).toBe(first.conversation_id);
  expect(second.assistant_response).toMatch(/used/);
});
