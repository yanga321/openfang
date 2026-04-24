# Project Omega — AI Coding Agents Guide

This document describes the project structure, conventions, and operational procedures for AI coding agents working on the Project Omega codebase.

---

## 1. Project Structure

The repository is organized into several key directories:

- `src/`: Contains the main application code.
  - `agents/`: Implementations of the various AI agents (Technical, ML, Pattern, Harmonic, Regime, Sentiment) and the `MasterCoordinator`.
  - `analysis/`: Technical indicators, pattern detection, and the `EnsembleAggregator`.
  - `api/`: External integrations, including the `PocketOptionClient` and `TelegramTradingBot`.
  - `config/`: Configuration settings and constants.
  - `database/`: SQLAlchemy models and repositories.
  - `execution/`: Order management and trade tracking.
  - `ml/`: Machine learning models, feature engineering, and training scripts.
  - `risk/`: Risk management, position sizing, and drawdown tracking.
  - `utils/`: Shared utilities, logging, and validators.
- `tests/`: Pytest test suite (unit, integration, e2e).
- `config/`: YAML profiles for different environments (dev, prod, test).
- `docker/`: Dockerfile and docker-compose configuration.
- `k8s/`: Kubernetes deployment manifests.
- `docs/`: System documentation (ARCHITECTURE, API, DEPLOYMENT, SECURITY, RUNBOOK).

---

## 2. Conventions

### 2.1. Configuration

- All configuration is managed via environment variables and validated using Pydantic in `src/config/settings.py`.
- The `.env` file is used for local development and should never be committed to version control.
- The `Settings` class enforces strict validation, including cross-field constraints (e.g., `DEFAULT_RISK_PER_TRADE <= MAX_RISK_PER_TRADE`).

### 2.2. Asynchronous I/O

- The application is heavily asynchronous, utilizing `asyncio` for concurrent operations.
- External API calls (Pocket Option, Telegram) and database interactions must be asynchronous.
- The `MasterCoordinator` uses `asyncio.gather` to fan out requests to the agent swarm concurrently.

### 2.3. Error Handling

- A typed exception hierarchy (`OmegaError -> RiskViolationError, BrokerError, RateLimitExceeded, ...`) is used to provide structured context for errors.
- Broad `except Exception:` blocks should be avoided in favor of catching specific exceptions.

### 2.4. Security

- Sensitive data (API keys, SSIDs) must be encrypted at rest using Fernet symmetric encryption (`utils.security.SecretBox`).
- The `ENCRYPTION_KEY` and `JWT_SECRET` must be strong, random strings in production.
- The Telegram bot enforces an allow-list (`ALLOWED_USER_IDS`) to restrict access.

### 2.5. Testing

- The test suite is located in the `tests/` directory and uses `pytest`.
- Tests should cover unit, integration, and end-to-end scenarios.
- The `SyntheticDataProvider` is used for offline testing and backtesting, but integration tests should eventually validate against real market data.

---

## 3. Operational Procedures

### 3.1. Adding a New Agent

1. Create a new file in `src/agents/` (e.g., `my_new_agent.py`).
2. Implement the agent class, inheriting from `BaseAgent`.
3. Override the `analyze` method to perform the agent's specific logic and return a `SignalVote`.
4. Register the new agent in the `MasterCoordinator`.

### 3.2. Updating Dependencies

1. Modify `requirements.txt` or `requirements-ml.txt` as needed.
2. Ensure that any new dependencies are secure and do not introduce vulnerabilities.
3. Run `pip-audit` to verify the security posture.

### 3.3. Running the Bot

1. Ensure the `.env` file is configured correctly.
2. Run the bot using `python -m src.main` or via Docker Compose (`docker-compose up -d`).
3. Monitor the logs for any errors or warnings.

### 3.4. Interacting with the Bot

- Use the Telegram interface to interact with the bot.
- Supported commands include `/start`, `/help`, `/signal`, `/trade`, `/auto`, `/risk`, `/stats`, `/balance`, `/status`, `/assets`, and `/stop`.
- The bot will respond with Markdown-formatted messages containing signal breakdowns, performance stats, and system status.
