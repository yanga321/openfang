"""Random-forest classifier wrapper — used as a sklearn-only baseline."""

from __future__ import annotations

from typing import Any

try:
    from sklearn.ensemble import RandomForestClassifier
    _HAS_SKLEARN = True
except Exception:  # pragma: no cover
    RandomForestClassifier = None  # type: ignore[assignment]
    _HAS_SKLEARN = False


def build_random_forest(**kwargs) -> Any:
    if not _HAS_SKLEARN:
        raise RuntimeError("scikit-learn is required for RandomForestClassifier.")
    defaults = {
        "n_estimators": 200,
        "max_depth": 8,
        "min_samples_leaf": 3,
        "n_jobs": -1,
        "random_state": 42,
    }
    defaults.update(kwargs)
    return RandomForestClassifier(**defaults)
