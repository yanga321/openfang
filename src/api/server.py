"""Lightweight HTTP control plane for Project Omega.

Exposes three endpoints suitable for Kubernetes probes and Prometheus scraping:

* ``GET /health``    - liveness probe; returns 200 as long as the process is up.
* ``GET /ready``     - readiness probe; returns 200 only when every registered
                       health check passes.
* ``GET /metrics``   - Prometheus exposition format with counters/gauges wired
                       via :mod:`src.observability.metrics`.

The server is implemented with pure ``aiohttp`` so we do not pull in a large
framework. It runs as an ``asyncio.Task`` alongside the Telegram bot and the
Pocket Option client and is shut down gracefully in ``main.py``.
"""

from __future__ import annotations

import asyncio
import json
from typing import Awaitable, Callable, Dict, Optional

from aiohttp import web

from ..observability import metrics
from ..utils.logger import get_logger

logger = get_logger(__name__)

HealthCheck = Callable[[], Awaitable[bool]]


class ControlPlaneServer:
    """HTTP server exposing health, readiness, and metrics."""

    def __init__(
        self,
        host: str = "0.0.0.0",
        port: int = 8080,
        version: str = "2.0.0",
    ) -> None:
        self.host = host
        self.port = port
        self.version = version
        self._checks: Dict[str, HealthCheck] = {}
        self._runner: Optional[web.AppRunner] = None
        self._site: Optional[web.TCPSite] = None

    # ---------------- public API ----------------

    def register_check(self, name: str, func: HealthCheck) -> None:
        """Register a readiness health check coroutine returning bool."""
        if not name or not callable(func):
            raise ValueError("Health check must have a name and be callable.")
        self._checks[name] = func

    async def start(self) -> None:
        app = web.Application()
        app.add_routes(
            [
                web.get("/health", self._handle_health),
                web.get("/healthz", self._handle_health),
                web.get("/ready", self._handle_ready),
                web.get("/readyz", self._handle_ready),
                web.get("/metrics", self._handle_metrics),
                web.get("/", self._handle_root),
            ]
        )
        self._runner = web.AppRunner(app, access_log=None)
        await self._runner.setup()
        self._site = web.TCPSite(self._runner, self.host, self.port)
        await self._site.start()
        logger.info("Control-plane HTTP server listening on {}:{}", self.host, self.port)

    async def stop(self) -> None:
        if self._site is not None:
            await self._site.stop()
            self._site = None
        if self._runner is not None:
            await self._runner.cleanup()
            self._runner = None
        logger.info("Control-plane HTTP server stopped.")

    # ---------------- handlers ----------------

    async def _handle_root(self, _request: web.Request) -> web.Response:
        payload = {
            "service": "project-omega",
            "version": self.version,
            "endpoints": ["/health", "/ready", "/metrics"],
        }
        return web.Response(text=json.dumps(payload), content_type="application/json")

    async def _handle_health(self, _request: web.Request) -> web.Response:
        return web.Response(
            text=json.dumps({"status": "ok", "version": self.version}),
            content_type="application/json",
        )

    async def _handle_ready(self, _request: web.Request) -> web.Response:
        results: Dict[str, bool] = {}
        overall = True
        for name, check in self._checks.items():
            try:
                ok = bool(await asyncio.wait_for(check(), timeout=2.0))
            except Exception as exc:  # pragma: no cover - defensive
                logger.warning("Health check '{}' raised: {}", name, exc)
                ok = False
            results[name] = ok
            overall = overall and ok
        status_code = 200 if overall else 503
        body = json.dumps({"ready": overall, "checks": results})
        return web.Response(text=body, status=status_code, content_type="application/json")

    async def _handle_metrics(self, _request: web.Request) -> web.Response:
        body, content_type = metrics.render()
        return web.Response(body=body, content_type=content_type)
