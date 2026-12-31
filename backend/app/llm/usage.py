from decimal import Decimal, InvalidOperation

# Rates are supplied as reviewed server configuration after live model verification.
# Missing prices yield None, never invented costs or a claim that inference is free.


def safe_cost(value):
    try:
        amount = Decimal(str(value))
        return str(amount) if amount.is_finite() and amount >= 0 else None
    except (InvalidOperation, TypeError, ValueError):
        return None


def estimated_cost(rates, inputs, outputs):
    if rates is None or inputs is None or outputs is None:
        return None
    input_rate, output_rate = map(Decimal, rates)
    return str((inputs * input_rate + outputs * output_rate) / Decimal(1_000_000))
