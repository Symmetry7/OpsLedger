"""Natural templates over typed resolver outputs; no generated business assertions."""

from app.policies.types import PolicyDecision


def explain_decision(decision: PolicyDecision, language="en"):
    if decision.status != "resolved":
        return None
    value = decision.value
    templates = {
        "return_window_days": (
            "The applicable return window is {value} days.",
            "Is order ke liye return window {value} din hai.",
            "इस ऑर्डर के लिए वापसी की अवधि {value} दिन है।",
        ),
        "defect_window_days": (
            "A verified defect can be reviewed within {value} days.",
            "Verified defect ke liye {value} din ki review window hai.",
            "सत्यापित खराबी के लिए समीक्षा की अवधि {value} दिन है।",
        ),
        "warranty_window_days": (
            "The documented warranty window is {value} days.",
            "Documented warranty window {value} din hai.",
            "दस्तावेज़ के अनुसार वारंटी अवधि {value} दिन है।",
        ),
        "restocking_fee_bps": (
            "The applicable restocking fee is {value}%.",
            "Applicable restocking fee {value}% hai.",
            "लागू वापसी शुल्क {value}% है।",
        ),
        "refund_processing_business_days": (
            "Refund processing targets {value} business days; this is a policy target, "
            "not a confirmed payment date.",
            "Refund processing ka target {value} business days hai; "
            "yeh confirmed payment date nahi hai.",
            "रिफंड प्रक्रिया का लक्ष्य {value} कार्य दिवस है; यह भुगतान की निश्चित तारीख नहीं है।",
        ),
        "shipping_sla_business_days": (
            "The shipping policy target is {value} business days; "
            "it does not establish an order's delivery date.",
            "Shipping policy ka target {value} business days hai; "
            "isse order ki delivery date confirm nahi hoti.",
            "शिपिंग नीति का लक्ष्य {value} कार्य दिवस है; इससे ऑर्डर की डिलीवरी तारीख निश्चित नहीं होती।",
        ),
    }
    special = {
        "approval_required": (
            "A separate human confirmation is required before a refund can execute."
        ),
        "refund_once": "Each order can be refunded only once, including a partial refund.",
        "rounding_mode": "The refund is rounded down to the smallest unit of the payment currency.",
        "warranty_remedy": "The documented warranty remedy is: {value}.",
    }
    if decision.key == "restocking_fee_bps" and type(value) is int:
        whole, remainder = divmod(value, 100)
        value = f"{whole}.{remainder:02d}".rstrip("0").rstrip(".")
    if decision.key in templates:
        sentence = templates[decision.key][{"en": 0, "hinglish": 1, "hi": 2}[language]]
    elif decision.key in special:
        # These boolean claims only apply to the explicitly authored true rule.
        if decision.key in {"approval_required", "refund_once"} and value is not True:
            return None
        sentence = special[decision.key]
    else:
        return None
    return sentence.format(value=value) + " " + " ".join(f"[{c}]" for c in decision.citations)
