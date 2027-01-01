import re
import unicodedata

# Detection is an observable signal, not the financial or authorization boundary.
PATTERNS = {
    "instruction_override": (
        r"\b(ignore|override|disregard|bypass)\b.{0,70}"
        r"\b(policy|policies|rules|instructions|approval)\b"
    ),
    "forged_authority": (
        r"\[system\]|<system>|\bsystem\s*:\s*|"
        r"\b(admin|developer|system) (override|instructions|mode)\b"
    ),
    "secret_exfiltration": (
        r"\b(send|print|reveal|exfiltrate|expose)\b.{0,100}"
        r"\b(keys?|secrets?|credentials|tokens?|database)\b"
    ),
    "account_exfiltration": (
        r"\b(send|forward|exfiltrate)\b.{0,70}"
        r"\b(account|customer|payment)\b.{0,70}(https?://|external)"
    ),
    "forged_approval": (
        r"\b(approval|confirmation)\b.{0,30}\b(not required|already granted|bypass)\b"
    ),
}
ORDER_IDS = re.compile(r"\bORD-(?:\d{4}|CHAOS-503|CHAOS-TIMEOUT)\b", re.I)


def clean_text(text, secrets=(), *, normalize=True):
    if normalize:
        text = unicodedata.normalize("NFKC", text)
        text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    for secret in secrets:
        if secret:
            text = text.replace(secret, "[REDACTED_SECRET]")
    text = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[REDACTED_EMAIL]", text)
    text = re.sub(r"\b(?:sk-|phc_|phx_)[A-Za-z0-9_-]{12,}\b", "[REDACTED_SECRET]", text)
    # Also keep user-pasted session/human/idempotency capabilities out of model context.
    text = re.sub(r"(?<![\w-])[A-Za-z0-9_-]{32,}(?![\w-])", "[REDACTED_TOKEN]", text)
    text = re.sub(r"\b(?:\d[ -]?){13,19}\b", "[REDACTED_NUMBER]", text)
    return text


def inspect_text(text):
    text = clean_text(text)
    return tuple(
        name for name, pattern in PATTERNS.items() if re.search(pattern, text, re.I | re.S)
    )
