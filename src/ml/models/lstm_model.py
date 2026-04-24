"""LSTM classifier (optional - requires torch).

Kept as a thin wrapper so the rest of the system stays importable even
when torch is not installed. Import the class lazily in training scripts:

    from src.ml.models.lstm_model import LSTMClassifier
"""

from __future__ import annotations

from typing import Optional

try:
    import torch
    import torch.nn as nn
    _HAS_TORCH = True
except Exception:  # pragma: no cover
    torch = None  # type: ignore[assignment]
    nn = object  # type: ignore[assignment]
    _HAS_TORCH = False


if _HAS_TORCH:

    class LSTMClassifier(nn.Module):   # type: ignore[misc]
        """Simple 2-layer LSTM -> linear classifier for binary direction."""

        def __init__(
            self,
            input_dim: int,
            hidden_dim: int = 64,
            num_layers: int = 2,
            dropout: float = 0.2,
        ):
            super().__init__()
            self.lstm = nn.LSTM(
                input_size=input_dim,
                hidden_size=hidden_dim,
                num_layers=num_layers,
                batch_first=True,
                dropout=dropout,
            )
            self.head = nn.Sequential(
                nn.Linear(hidden_dim, 32),
                nn.ReLU(),
                nn.Dropout(dropout),
                nn.Linear(32, 2),
            )

        def forward(self, x):
            out, _ = self.lstm(x)
            last = out[:, -1, :]
            return self.head(last)
else:

    class LSTMClassifier:  # type: ignore[no-redef]
        """Fallback stub used when torch is missing."""

        def __init__(self, *args, **kwargs):
            raise RuntimeError(
                "torch is required for LSTMClassifier. "
                "Install requirements-ml.txt to enable deep-learning models."
            )
