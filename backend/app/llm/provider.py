"""Official ADK native Gemini adapter, explicitly keyed and bounded. No provider fallback."""

import logging

from google import genai
from google.adk.models.google_llm import Gemini
from google.genai import types


class ProviderUnavailable(Exception):
    def __init__(self, code="provider_unavailable"):
        self.code = code
        super().__init__(code)


def configure_sdk_logging():
    """Keep SDK raw errors/prompts out of logs; callbacks emit sanitized metadata."""
    for name in ("google_adk", "google.adk", "google_genai", "google.genai"):
        logger = logging.getLogger(name)
        logger.handlers = [logging.NullHandler()]
        logger.propagate = False


def native_model(settings, model):
    if not settings.google_api_key:
        raise ProviderUnavailable("google_api_key_missing")
    if not model:
        raise ProviderUnavailable("verified_model_not_configured")
    retry = types.HttpRetryOptions(attempts=1)
    client = genai.Client(
        api_key=settings.google_api_key.get_secret_value(),
        vertexai=False,
        http_options=types.HttpOptions(
            timeout=settings.agent_model_timeout_seconds * 1000,
            retry_options=retry,
        ),
    )
    return Gemini(model=model, client=client, retry_options=retry), client
