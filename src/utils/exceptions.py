"""Typed exception hierarchy for Project Omega.

Every recoverable error in the system should raise a subclass of `OmegaError`.
This allows callers (risk manager, order manager, Telegram handlers) to
distinguish between transient infrastructure problems, domain-level rule
violations, and unrecoverable configuration errors without relying on string
matching.
"""

from __future__ import annotations

from typing import Any, Dict, Optional


class OmegaError(Exception):
    """Base class for all Omega-specific exceptions."""

    default_severity: str = "ERROR"

    def __init__(
        self,
        message: str,
        *,
        code: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        severity: Optional[str] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code or self.__class__.__name__
        self.context: Dict[str, Any] = dict(context or {})
        self.severity = severity or self.default_severity

    def to_dict(self) -> Dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "severity": self.severity,
            "context": self.context,
        }


# ----------------------------- Configuration -----------------------------

class ConfigurationError(OmegaError):
    """Raised when required configuration is missing or invalid."""

    default_severity = "CRITICAL"


class SecretsError(ConfigurationError):
    """Raised when a secret cannot be decrypted or is malformed."""


# ----------------------------- Infrastructure -----------------------------

class InfrastructureError(OmegaError):
    """Raised for transient infrastructure failures (DB, Redis, network)."""

    default_severity = "WARNING"


class DatabaseError(InfrastructureError):
    """Raised when a database operation fails."""


class CacheError(InfrastructureError):
    """Raised when the cache backend is unreachable or returns malformed data."""


class RateLimitExceeded(InfrastructureError):
    """Raised when a rate-limited endpoint is called too frequently."""


# ----------------------------- Market data -----------------------------

class MarketDataError(OmegaError):
    """Base class for market data issues."""


class NoMarketDataError(MarketDataError):
    """Raised when no candles are available for the requested asset/timeframe."""


class StaleMarketDataError(MarketDataError):
    """Raised when the cached data is older than the freshness threshold."""


# ----------------------------- Broker -----------------------------

class BrokerError(OmegaError):
    """Base class for Pocket Option / broker-related failures."""


class BrokerConnectionError(BrokerError):
    """Raised when the WebSocket/HTTP connection cannot be established."""


class BrokerAuthError(BrokerError):
    """Raised when authentication with the broker fails (bad SSID)."""

    default_severity = "CRITICAL"


class OrderRejectedError(BrokerError):
    """Raised when the broker explicitly rejects an order."""


# ----------------------------- Trading domain -----------------------------

class TradingError(OmegaError):
    """Base class for business-rule violations in the trading domain."""


class RiskViolationError(TradingError):
    """Raised when a trade is blocked by the risk manager."""

    default_severity = "WARNING"


class InvalidSignalError(TradingError):
    """Raised when a signal fails validation before being acted upon."""


class InsufficientBalanceError(TradingError):
    """Raised when the account balance is below the required stake."""


# ----------------------------- Agents / Intelligence -----------------------------

class AgentError(OmegaError):
    """Base class for failures inside an AI agent."""


class AgentTimeoutError(AgentError):
    """Raised when an agent exceeds its analyze() deadline."""


class ModelInferenceError(AgentError):
    """Raised when a machine-learning model fails at inference time."""
