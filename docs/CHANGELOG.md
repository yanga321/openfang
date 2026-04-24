# Changelog

All notable changes to Project Omega will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- **Bayesian Ensemble Aggregator:** Replaced static weights with dynamic Beta posteriors that update online after every trade.
- **Strategy Rotator:** Added regime-based strategy selection (Momentum, Mean Reversion, Breakout, Range) using Hurst exponent and ADX.
- **Multi-Timeframe Confluence:** Added HTF alignment checks to filter out low-probability M1 signals.
- **MARL Subsystem:** Added a pure-Python multi-agent reinforcement learning environment and local trainer, with hooks for Ray RLlib.
- **Backtesting Engine:** Added an event-driven backtester that replays historical candles through the production `MasterCoordinator`.
- **Walk-Forward Evaluator:** Added rolling train/test window evaluation for robust strategy validation.
- **Reporting Module:** Added Markdown, HTML, and JSON performance report generation.
- **Alembic Migrations:** Added full database schema versioning and initial migration script.
- **WebSocket Client:** Upgraded the Pocket Option client with a real WebSocket handshake, heartbeat, and exponential backoff reconnection.
- **Observability:** Added a Prometheus `/metrics` endpoint and a pure-Python fallback for tracking trade counts, win rates, and agent latencies.
- **Security Hardening:** Added strict Pydantic validators, Fernet-based secret encryption, and typed exception hierarchies.
- **Comprehensive Test Suite:** Added unit, integration, and E2E tests covering the core engine, risk manager, and intelligence layer.
- **Documentation:** Added ARCHITECTURE, API, DEPLOYMENT, SECURITY, RUNBOOK, OBSERVABILITY, and TESTING guides.

### Changed
- Refactored `MasterCoordinator` to support strategy rotation, confluence, and agent timeouts.
- Upgraded `RiskManager` to enforce daily loss limits, maximum drawdown, and consecutive loss circuit breakers.
- Hardened `Settings` to reject default secrets in production and enforce cross-field invariants.

### Fixed
- Resolved import errors and syntax issues across the entire codebase.
- Fixed settings validators to correctly parse environment variables and aliases.
