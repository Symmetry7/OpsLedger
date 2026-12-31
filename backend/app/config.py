from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env", env_file_encoding="utf-8-sig", extra="ignore"
    )

    database_url: str = Field(default=f"sqlite:///{(ROOT / 'opsledger.db').as_posix()}", repr=False)
    database_url_unpooled: SecretStr | None = Field(default=None, repr=False)
    cors_origins: list[str] = ["http://localhost:5173"]
    policy_min_score: float = Field(default=0.5, ge=0, allow_inf_nan=False)
    policy_min_query_coverage: float = Field(default=0.8, gt=0, le=1, allow_inf_nan=False)
    google_api_key: SecretStr | None = Field(default=None, repr=False)
    # Set only after the secure connectivity gate verifies account access/function calls.
    llm_model: str = ""
    llm_high_capability_model: str = ""
    llm_token_prices: dict[str, tuple[Decimal, Decimal]] = Field(default_factory=dict)
    agent_max_llm_calls: int = Field(default=4, ge=1, le=8)
    agent_max_output_tokens: int = Field(default=512, ge=64, le=2048)
    agent_thinking_level: Literal["default", "minimal", "low", "medium", "high"] = "minimal"
    agent_max_context_bytes: int = Field(default=24000, ge=4000, le=64000)
    agent_history_messages: int = Field(default=8, ge=0, le=20)
    agent_request_timeout_seconds: int = Field(default=40, ge=5, le=90)
    agent_model_timeout_seconds: int = Field(default=12, ge=1, le=30)
    agent_max_ticket_requests: int = Field(default=30, ge=1, le=100)
    agent_max_ticket_tokens: int = Field(default=500000, ge=4000, le=2000000)
    agent_requests_per_minute: int = Field(default=6, ge=1, le=30)
    agent_global_requests_per_day: int = Field(default=100, ge=1, le=1000)
    posthog_enabled: bool = False
    posthog_project_api_key: SecretStr | None = Field(default=None, repr=False)
    posthog_host: str = "https://us.i.posthog.com"
    posthog_experiment_key: str | None = None
    retrieval_mode: Literal["bm25", "vector", "hybrid"] = "bm25"
    enable_semantic_retrieval: bool = False
    embedding_model_dir: Path = ROOT / ".cache" / "minilm-model"
    embedding_index_dir: Path = ROOT / ".cache" / "policy-index"
    semantic_min_similarity: float = Field(default=0.6, ge=0, le=1, allow_inf_nan=False)

    @property
    def migration_database_url(self) -> str:
        """Prefer a direct migration connection; preserve SQLite and explicit test URLs."""
        from sqlalchemy.engine import make_url

        direct = (
            self.database_url_unpooled.get_secret_value() if self.database_url_unpooled else None
        )
        value = direct or self.database_url
        try:
            host = make_url(value).host or ""
        except Exception:
            raise ValueError(
                "Invalid migration database URL; connection details withheld"
            ) from None
        if "-pooler." in host:
            raise ValueError("Alembic requires a direct DATABASE_URL_UNPOOLED connection")
        return value

    @field_validator("llm_token_prices")
    @classmethod
    def valid_token_prices(cls, prices):
        if any(
            not amount.is_finite() or amount < 0 for rates in prices.values() for amount in rates
        ):
            raise ValueError("Token prices must be finite nonnegative decimal rates")
        return prices

    @field_validator("posthog_host")
    @classmethod
    def valid_telemetry_host(cls, value):
        from urllib.parse import urlparse

        parsed = urlparse(value)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or parsed.path not in {"", "/"}
        ):
            raise ValueError("PostHog host must be an HTTPS origin without credentials or query")
        return value.rstrip("/")

    @field_validator("llm_model", "llm_high_capability_model")
    @classmethod
    def valid_gemini_model_name(cls, value):
        import re

        if value and not re.fullmatch(r"gemini-[a-z0-9._-]{1,100}", value):
            raise ValueError("Configure an exact Gemini model ID verified by the connectivity gate")
        return value
