import { test, expect } from "@playwright/test";

test("an HTML API response is rejected instead of becoming application data", async ({
  page,
}) => {
  await page.goto("/");
  await page.route("**/api/deployment-routing-probe", (route) =>
    route.fulfill({
      status: 200,
      contentType: "text/html",
      body: "<!doctype html><h1>Wrong SPA route</h1>",
    }),
  );
  const result = await page.evaluate(async () => {
    // Exercise the real Vite-transformed client, without submitting a financial action.
    const path = "/src/api.ts";
    const { api } = await import(/* @vite-ignore */ path);
    try {
      await api("/api/deployment-routing-probe");
      return "accepted";
    } catch (error) {
      return error instanceof Error ? error.message : "unknown";
    }
  });
  expect(result).toContain("unexpected response");
});
