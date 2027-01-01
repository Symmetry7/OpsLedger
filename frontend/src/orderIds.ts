// User-input normalization only. Ownership is always checked by the backend.
// Keep behavior aligned with app/order_ids.py and the shared contract fixtures.
export function parseOrderReference(message: string): {
  orderId: string | null;
  error: string | null;
} {
  const ids = new Set<string>();
  let invalid = false;
  const candidates = message.matchAll(
    /(?<![\p{L}\p{N}\p{M}_-])ORD(?=[\p{Nd}\s-]|$)[ \t]*(?:-[ \t]*)?[^\s,?!;:()\[\]{}“”‘’।«»"']*/giu,
  );
  for (const match of candidates) {
    const token = match[0].replace(/\.+$/, "");
    const normal = /^ORD[ \t]*(?:-[ \t]*)?([0-9]{4})$/i.exec(token);
    if (normal) ids.add(`ORD-${normal[1]}`);
    else if (/^ORD-CHAOS-(503|TIMEOUT)$/i.test(token))
      ids.add(token.toUpperCase());
    else invalid = true;
  }
  return invalid
    ? { orderId: null, error: "invalid_order_id" }
    : ids.size > 1
      ? { orderId: null, error: "ambiguous_order" }
      : { orderId: ids.values().next().value ?? null, error: null };
}
