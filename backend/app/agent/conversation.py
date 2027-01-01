"""Exact-match social replies: no model, tools, persistence, or business authority."""

import re


def small_talk_reply(message):
    normalized = re.sub(r"[.!?,।]+", " ", message.casefold())
    normalized = re.sub(r"\s+", " ", normalized).strip()
    groups = (
        (
            ("hi", "hello", "hey", "hey there", "hello there", "good morning", "good evening"),
            "Hey! How can I help you today?",
        ),
        (
            ("how are you", "how are you doing", "hi how are you"),
            "I'm doing well! How can I help you today?",
        ),
        (
            (
                "kaise ho",
                "aap kaise hain",
                "kaisa hai",
                "kya haal hai",
                "hi kaise ho",
                "kaise hain",
            ),
            "Main achha hoon! Aap kaise hain?",
        ),
        (("कैसे हो", "आप कैसे हैं", "क्या हाल है"), "मैं अच्छा हूँ! आप कैसे हैं?"),
        (("namaste", "namaskar"), "Namaste! Main aapki kaise madad kar sakta hoon?"),
        (("नमस्ते", "नमस्कार"), "नमस्ते! मैं आपकी कैसे मदद कर सकता हूँ?"),
        (
            ("thank you", "thanks", "thanks a lot", "thank you so much", "thankyou"),
            "You're welcome! Happy to help.",
        ),
        (
            ("shukriya", "dhanyavaad", "dhanyavad", "thanks bhai", "thank you bhai"),
            "Aapka swagat hai! Madad karke khushi hui.",
        ),
        (("शुक्रिया", "धन्यवाद"), "आपका स्वागत है! मदद करके खुशी हुई।"),
        (("bye", "goodbye", "see you"), "Take care! I'm here whenever you need help."),
    )
    return next((reply for phrases, reply in groups if normalized in phrases), None)
