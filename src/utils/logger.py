"""Logging configuration based on loguru.

Provides:
    configure_logging()  - install console + file handlers once
    get_logger(name)     - return a bound logger instance
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any

from loguru import logger

_CONFIGURED = False


def configure_logging(level: str | None = None, log_dir: str = "logs") -> "logger":  # type: ignore[valid-type]
    """Install loguru sinks (idempotent)."""
    global _CONFIGURED
    if _CONFIGURED:
        return logger

    # Resolve log level
    lvl = (level or os.getenv("LOG_LEVEL", "INFO")).upper()

    logger.remove()

    # Console sink
    logger.add(
        sys.stdout,
        level=lvl,
        enqueue=False,
        backtrace=False,
        diagnose=False,
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
            "<level>{message}</level>"
        ),
        colorize=True,
    )

    # File sink (rotated daily, retained 14 days)
    try:
        Path(log_dir).mkdir(parents=True, exist_ok=True)
        logger.add(
            f"{log_dir}/omega_{{time:YYYY-MM-DD}}.log",
            rotation="00:00",
            retention="14 days",
            level=lvl,
            format=(
                "{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | "
                "{name}:{function}:{line} | {message}"
            ),
            enqueue=True,
        )
    except Exception as exc:  # pragma: no cover
        logger.warning(f"Could not create file log sink: {exc}")

    _CONFIGURED = True
    logger.debug("Logging configured at level {}", lvl)
    return logger


def get_logger(name: str | None = None) -> Any:
    """Return a bound logger with the given component name."""
    configure_logging()
    if name:
        return logger.bind(component=name)
    return logger
