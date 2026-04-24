"""Application settings loaded from environment variables / .env file.

Senior-grade hardening:

* Every numeric field is bounded via ``Field(ge=, le=)`` so an invalid
  ``.env`` fails fast at process start-up rather than at trade time.
* A composite ``@model_validator`` enforces cross-field invariants
  (e.g. ``default_risk_per_trade`` must be <= ``max_risk_per_trade``).
* Production deployments must set real secrets; the "change-me" defaults
  are rejected when ``ENVIRONMENT=production``.
* ``allowed_user_id_list`` is exposed as a typed property so the Telegram
  layer never has to parse CSV again.
"""

from __future__ import annotations

from functools import lru_cache
from typing import List, Optional

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


_PLACEHOLDER_ENCRYPTION_KEY = "change-me-to-a-32-byte-random-string"
_PLACEHOLDER_JWT_SECRET = "change-me-to-a-random-secret"


class Settings(BaseSettings):
    """Strongly-typed settings container."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ----------------------------- Runtime -----------------------------
    environment: str = Field("development", alias="ENVIRONMENT")
    log_level: str = Field("INFO", alias="LOG_LEVEL")
    sentry_dsn: Optional[str] = Field(None, alias="SENTRY_DSN")

    # ---------------------------- Telegram -----------------------------
    telegram_bot_token: str = Field("", alias="TELEGRAM_BOT_TOKEN")
    admin_user_id: int = Field(0, alias="ADMIN_USER_ID")
    allowed_user_ids: str = Field("", alias="ALLOWED_USER_IDS")

    # -------------------------- Pocket Option --------------------------
    po_ssid: str = Field("", alias="POCKET_OPTION_SSID")
    po_demo_ssid: str = Field("", alias="PO_DEMO_SSID")
    po_is_demo: bool = Field(True, alias="PO_IS_DEMO")
    po_ws_url: str = Field("wss://ws.pocketoption.com/v2", alias="PO_WS_URL")
    po_reconnect_attempts: int = Field(5, ge=0, le=100, alias="PO_RECONNECT_ATTEMPTS")
    po_reconnect_delay: float = Field(5.0, ge=0.0, le=300.0, alias="PO_RECONNECT_DELAY")

    # ---------------------------- Database -----------------------------
    database_url: str = Field(
        "sqlite+aiosqlite:///./data/omega.db", alias="DATABASE_URL"
    )
    redis_url: str = Field("redis://localhost:6379/0", alias="REDIS_URL")
    redis_enabled: bool = Field(False, alias="REDIS_ENABLED")

    # ------------------------------ Server ------------------------------
    http_host: str = Field("0.0.0.0", alias="HTTP_HOST")
    http_port: int = Field(8080, ge=1, le=65535, alias="HTTP_PORT")
    enable_http_server: bool = Field(True, alias="ENABLE_HTTP_SERVER")

    # ------------------------------- LLM -------------------------------
    llm_provider: str = Field("openai", alias="LLM_PROVIDER")
    llm_model: str = Field("gpt-4o-mini", alias="LLM_MODEL")
    llm_base_url: Optional[str] = Field(None, alias="LLM_BASE_URL")
    llm_timeout_seconds: float = Field(20.0, ge=1.0, le=120.0, alias="LLM_TIMEOUT_SECONDS")
    openai_api_key: Optional[str] = Field(None, alias="OPENAI_API_KEY")
    anthropic_api_key: Optional[str] = Field(None, alias="ANTHROPIC_API_KEY")
    deepseek_api_key: Optional[str] = Field(None, alias="DEEPSEEK_API_KEY")

    # -------------------------- External Data --------------------------
    newsapi_key: Optional[str] = Field(None, alias="NEWSAPI_KEY")
    twitter_bearer_token: Optional[str] = Field(None, alias="TWITTER_BEARER_TOKEN")

    # ----------------------------- Security ----------------------------
    encryption_key: str = Field(_PLACEHOLDER_ENCRYPTION_KEY, alias="ENCRYPTION_KEY")
    jwt_secret: str = Field(_PLACEHOLDER_JWT_SECRET, alias="JWT_SECRET")

    # ----------------------------- Trading -----------------------------
    default_risk_per_trade: float = Field(0.02, ge=0.0001, le=0.5, alias="DEFAULT_RISK_PER_TRADE")
    max_risk_per_trade: float = Field(0.05, ge=0.0001, le=0.5, alias="MAX_RISK_PER_TRADE")
    min_payout: float = Field(0.75, ge=0.1, le=1.0, alias="MIN_PAYOUT")
    max_consecutive_losses: int = Field(3, ge=1, le=20, alias="MAX_CONSECUTIVE_LOSSES")
    daily_loss_limit: float = Field(0.10, ge=0.01, le=1.0, alias="DAILY_LOSS_LIMIT")
    max_drawdown: float = Field(0.20, ge=0.01, le=1.0, alias="MAX_DRAWDOWN")
    default_expiry_seconds: int = Field(300, ge=5, le=86400, alias="DEFAULT_EXPIRY_SECONDS")
    min_confidence_to_trade: float = Field(0.70, ge=0.0, le=1.0, alias="MIN_CONFIDENCE_TO_TRADE")
    kelly_fraction: float = Field(0.25, ge=0.01, le=1.0, alias="KELLY_FRACTION")
    cvar_confidence: float = Field(0.95, ge=0.5, le=0.999, alias="CVAR_CONFIDENCE")

    # --------------------------- Observability -------------------------
    metrics_enabled: bool = Field(True, alias="METRICS_ENABLED")

    # --------------------------- Validators ----------------------------

    @field_validator("environment")
    @classmethod
    def _validate_env(cls, v: str) -> str:
        v = v.lower()
        if v not in {"development", "staging", "production", "testing"}:
            raise ValueError(f"Unknown environment: {v}")
        return v

    @field_validator("log_level")
    @classmethod
    def _validate_log_level(cls, v: str) -> str:
        v = v.upper()
        allowed = {"TRACE", "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        if v not in allowed:
            raise ValueError(f"Invalid log level: {v}; must be one of {sorted(allowed)}")
        return v

    @field_validator("llm_provider")
    @classmethod
    def _validate_llm_provider(cls, v: str) -> str:
        v = v.lower()
        if v not in {"openai", "anthropic", "deepseek", "vllm", "ollama", "none"}:
            raise ValueError(f"Unknown LLM provider: {v}")
        return v

    @model_validator(mode="after")
    def _enforce_cross_field_rules(self) -> "Settings":
        if self.default_risk_per_trade > self.max_risk_per_trade:
            raise ValueError(
                "DEFAULT_RISK_PER_TRADE must be <= MAX_RISK_PER_TRADE "
                f"(got {self.default_risk_per_trade} vs {self.max_risk_per_trade})"
            )
        if self.daily_loss_limit < self.max_risk_per_trade:
            raise ValueError(
                "DAILY_LOSS_LIMIT must be >= MAX_RISK_PER_TRADE "
                f"(got {self.daily_loss_limit} vs {self.max_risk_per_trade})"
            )

        if self.environment == "production":
            if self.telegram_bot_token == "":
                raise ValueError("TELEGRAM_BOT_TOKEN is required in production.")
            if self.admin_user_id == 0:
                raise ValueError("ADMIN_USER_ID is required in production.")
            if self.encryption_key in ("", _PLACEHOLDER_ENCRYPTION_KEY):
                raise ValueError(
                    "ENCRYPTION_KEY must be set to a strong random value in production."
                )
            if self.jwt_secret in ("", _PLACEHOLDER_JWT_SECRET):
                raise ValueError("JWT_SECRET must be set to a strong random value in production.")
            if not self.po_is_demo and not self.po_ssid:
                raise ValueError("POCKET_OPTION_SSID is required when PO_IS_DEMO is false.")

        return self

    # --------------------------- Properties ----------------------------

    @property
    def allowed_user_id_list(self) -> List[int]:
        """Parse the ALLOWED_USER_IDS CSV env var into ints (admin included)."""
        ids: List[int] = []
        if self.admin_user_id:
            ids.append(int(self.admin_user_id))
        if self.allowed_user_ids:
            for part in self.allowed_user_ids.split(","):
                part = part.strip()
                if not part:
                    continue
                try:
                    ids.append(int(part))
                except ValueError:
                    continue
        return list(dict.fromkeys(ids))

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def is_testing(self) -> bool:
        return self.environment == "testing"

    @property
    def active_ssid(self) -> str:
        """Return the SSID matching the configured demo/live mode."""
        return self.po_demo_ssid if self.po_is_demo else self.po_ssid

    @property
    def using_sqlite(self) -> bool:
        return self.database_url.startswith(("sqlite", "sqlite+aiosqlite"))


@lru_cache()
def get_settings() -> Settings:
    """Cached settings accessor."""
    return Settings()


def reload_settings() -> Settings:
    """Clear the LRU cache and re-instantiate settings; useful in tests."""
    get_settings.cache_clear()
    return get_settings()
