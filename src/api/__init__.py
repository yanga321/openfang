"""External API integrations (Pocket Option, Telegram, data providers)."""

from .pocket_option import Candle, PocketOptionClient
from .data_providers import SyntheticDataProvider, MarketDataProvider

__all__ = [
    "Candle",
    "PocketOptionClient",
    "MarketDataProvider",
    "SyntheticDataProvider",
]
