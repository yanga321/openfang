"""Simple stacking ensemble of ML base-models.

Keeps the implementation pure-sklearn so it works in the baseline env.
"""

from __future__ import annotations

from typing import Any, List

import numpy as np


class StackingBinaryEnsemble:
    """Soft-voting ensemble that averages P(class=1) over base models."""

    def __init__(self, base_models: List[Any]):
        if not base_models:
            raise ValueError("At least one base model is required.")
        self.base_models = base_models

    def fit(self, X, y):
        for m in self.base_models:
            m.fit(X, y)
        return self

    def predict_proba(self, X):
        probs = [m.predict_proba(X)[:, 1] for m in self.base_models]
        avg = np.mean(np.stack(probs, axis=0), axis=0)
        return np.stack([1 - avg, avg], axis=1)

    def predict(self, X, threshold: float = 0.5):
        p = self.predict_proba(X)[:, 1]
        return (p >= threshold).astype(int)
