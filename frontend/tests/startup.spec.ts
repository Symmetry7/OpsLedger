import { test, expect, type Page } from "@playwright/test";

const metadata = {
  server_date: "2026-12-31",
  presets: [
    {
      id: "policy",
      label: "Policy conflict",
      order_id: "ORD-0001",
      account_id: "ACC-001",
      message: "Check policy",
      chaos: false,
      reason: "return",
    },
  ],
  retrieval_modes: ["vector", "hybrid"],
  model: "test",
  inference_source: "explicit_test_provider",
  posthog_status: "disabled",
  posthog_delivery_verified: false,
  accounts: [],
};

async function startupRoutes(
  page: Page,
  failure: "gateway" | "html" | "invalid",
) {
  let ready = false;
  let attempts = 0;
  const writes: string[] = [];
  page.on("request", (request) => {
    if (request.url().includes("/api/") && request.method() !== "GET")
      writes.push(request.method());
  });
  await page.route("**/api/orders*", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/ui/metadata", async (route) => {
    attempts++;
    if (ready) return route.fulfill({ json: metadata });
    if (failure === "html")
      return route.fulfill({
        status: 200,
        contentType: "text/html",
        body: "<html>Starting service</html>",
      });
    return route.fulfill({
      status: failure === "gateway" ? 502 : 401,
      json: { detail: "Not ready" },
    });
  });
  return {
    ready: () => {
      ready = true;
    },
    attempts: () => attempts,
    writes,
  };
}

for (const failure of ["gateway", "html"] as const) {
  test(`startup quietly retries ${failure} and recovers without user input`, async ({
    page,
  }) => {
    const mock = await startupRoutes(page, failure);
    await page.goto("/");
    await expect(
      page.getByText("Connecting to the backend…", { exact: false }),
    ).toBeVisible();
    await expect(page.locator(".ops-global-error")).toHaveCount(0);
    await expect(
      page.getByRole("button", { name: "Send ticket message" }),
    ).toBeDisabled();
    await expect
      .poll(mock.attempts, { timeout: 12_000 })
      .toBeGreaterThanOrEqual(2);
    mock.ready();
    await expect(
      page.getByRole("button", { name: "Policy conflict", exact: true }),
    ).toBeVisible({ timeout: 15_000 });
    await expect(page.locator(".ops-global-error")).toHaveCount(0);
    await expect(
      page.getByText("Connecting to the backend…", { exact: false }),
    ).toHaveCount(0);
    expect(mock.writes).toEqual([]);
  });
}

test("non-transient startup error remains visible with a manual retry", async ({
  page,
}) => {
  const mock = await startupRoutes(page, "invalid");
  await page.goto("/");
  await expect(page.locator(".ops-global-error")).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Retry connection" }),
  ).toBeVisible();
  mock.ready();
  await page.getByRole("button", { name: "Retry connection" }).click();
  await expect(
    page.getByRole("button", { name: "Policy conflict", exact: true }),
  ).toBeVisible();
  await expect(page.locator(".ops-global-error")).toHaveCount(0);
  expect(mock.writes).toEqual([]);
});

test("a persistent outage has a bounded wait and still offers manual recovery", async ({
  page,
}) => {
  await page.clock.install();
  const mock = await startupRoutes(page, "gateway");
  await page.goto("/");
  await expect.poll(mock.attempts).toBeGreaterThanOrEqual(1);
  await expect(
    page.getByText("Connecting to the backend…", { exact: false }),
  ).toBeVisible();
  await page.clock.fastForward(151_000);
  await expect(
    page.getByText("The backend is taking longer than expected.", {
      exact: false,
    }),
  ).toBeVisible();
  mock.ready();
  await page.getByRole("button", { name: "Retry connection" }).click();
  await expect(
    page.getByRole("button", { name: "Policy conflict", exact: true }),
  ).toBeVisible();
  expect(mock.writes).toEqual([]);
});
