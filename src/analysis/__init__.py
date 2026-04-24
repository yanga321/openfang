"""Technical analysis, pattern recognition and ensemble aggregation."""

from .indicators import IndicatorEngine, IndicatorBundle
from .patterns import PatternDetector
from .signals import Signal, SignalVote
from .ensemble import EnsembleAggregator, EnsembleResult

__all__ = [
    "IndicatorEngine",
    "IndicatorBundle",
    "PatternDetector",
    "Signal",
    "SignalVote",
    "EnsembleAggregator",
    "EnsembleResult",
]
