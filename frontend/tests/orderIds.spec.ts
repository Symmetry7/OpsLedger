import { test, expect } from "@playwright/test";
import { readFileSync } from "node:fs";
import { parseOrderReference } from "../src/orderIds";

const cases = JSON.parse(
  readFileSync(
    new URL("../../backend/tests/order_id_contract.json", import.meta.url),
    "utf8",
  ),
) as [string, string | null, string | null][];
for (const [message, orderId, error] of cases) {
  test(`order identifier contract: ${message}`, () => {
    expect(parseOrderReference(message)).toEqual({ orderId, error });
  });
}
