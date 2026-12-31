"""Deterministic, operation-frozen fault profiles for the two synthetic fixtures only."""


def lookup_unavailable(scenario: str | None, profile: str, attempt: int) -> bool:
    return scenario == "lookup_503" and profile != "off" and (profile == "exhaust" or attempt <= 2)


def payment_fault(scenario: str | None, profile: str, attempt: int) -> str | None:
    if scenario != "shipment_cancel_refund_timeout" or profile == "off":
        return None
    if profile == "ambiguous":
        return "unknown"
    if profile == "compensate":
        return "absent"
    if attempt == 1:
        return "absent" if profile == "before_commit" else "committed"
    return None
