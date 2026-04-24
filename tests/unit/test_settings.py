"""Unit tests for Pydantic settings hardening.

These tests exercise the validators through the same path production uses:
environment variables read via ``Settings()`` aliases. Each test gets a
clean environment (everything in ``_ALL_KEYS`` is cleared) and then sets
only the keys it needs, so there is no cross-test leakage.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.config.settings import Settings

# All env keys this module cares about - cleared at the start of each test.
_ALL_KEYS = [
    "ENVIRONMENT", "LOG_LEVEL", "TELEGRAM_BOT_TOKEN", "ADMIN_USER_ID",
    "ENCRYPTION_KEY", "JWT_SECRET",
    "DEFAULT_RISK_PER_TRADE", "MAX_RISK_PER_TRADE", "DAILY_LOSS_LIMIT",
    "MAX_DRAWDOWN", "MIN_CONFIDENCE_TO_TRADE", "MIN_PAYOUT",
    "POCKET_OPTION_SSID", "PO_DEMO_SSID", "PO_IS_DEMO",
    "LLM_PROVIDER", "DATABASE_URL", "ALLOWED_USER_IDS",
]


@pytest.fixture
def clean_env(monkeypatch):
    for k in _ALL_KEYS:
        monkeypatch.delenv(k, raising=False)
    # Minimum viable dev environment.
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "t")
    monkeypatch.setenv("ADMIN_USER_ID", "1")
    monkeypatch.setenv("ENCRYPTION_KEY", "x" * 40)
    monkeypatch.setenv("JWT_SECRET", "y" * 40)
    return monkeypatch


def test_valid_settings_parse_cleanly(clean_env):
    s = Settings()
    assert s.environment == "development"
    assert s.allowed_user_id_list == [1]


def test_default_risk_cannot_exceed_max_risk(clean_env):
    clean_env.setenv("DEFAULT_RISK_PER_TRADE", "0.1")
    clean_env.setenv("MAX_RISK_PER_TRADE", "0.05")
    clean_env.setenv("DAILY_LOSS_LIMIT", "0.2")
    with pytest.raises(ValidationError):
        Settings()


def test_daily_loss_limit_must_cover_max_risk(clean_env):
    clean_env.setenv("MAX_RISK_PER_TRADE", "0.05")
    clean_env.setenv("DAILY_LOSS_LIMIT", "0.01")
    with pytest.raises(ValidationError):
        Settings()


def test_production_requires_real_secrets(clean_env):
    clean_env.setenv("ENVIRONMENT", "production")
    clean_env.setenv("ENCRYPTION_KEY", "change-me-to-a-32-byte-random-string")
    with pytest.raises(ValidationError):
        Settings()


def test_log_level_case_insensitive(clean_env):
    clean_env.setenv("LOG_LEVEL", "debug")
    s = Settings()
    assert s.log_level == "DEBUG"


def test_unknown_llm_provider_rejected(clean_env):
    clean_env.setenv("LLM_PROVIDER", "not-a-provider")
    with pytest.raises(ValidationError):
        Settings()


def test_allowed_user_ids_parsing(clean_env):
    clean_env.setenv("ALLOWED_USER_IDS", "42, 99, not-an-int, 7")
    s = Settings()
    ids = s.allowed_user_id_list
    # admin (1) included, plus the valid parsed values, preserving order.
    assert 1 in ids and 42 in ids and 99 in ids and 7 in ids
