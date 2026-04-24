# Project Omega — AI-Powered Pocket Options Trading Bot

**Version:** 2.0.0  
**Status:** Reference implementation / scaffold

Project Omega is a production-minded reference implementation of a multi-agent, AI-powered Telegram bot for Pocket Options binary-style trading. It is built from the five Project Omega specification documents (architecture, implementation guide, technical guide, executive summary, and revolutionary architecture) and focuses on a **runnable, well-layered baseline** rather than a from-day-one GPU stack.

> ⚠️ **Disclaimer.** Binary-options trading is high risk and may be illegal in your jurisdiction. This code is provided for educational and research purposes. Run it in **demo mode** first. The authors assume no responsibility for losses.

---

## Highlights

- **Multi-agent swarm** (technical, ML, pattern, harmonic, regime, sentiment) aggregated via a weighted-voting ensemble.
- **Risk management** with Kelly position sizing, circuit breakers, daily-loss / drawdown / consecutive-loss guards and cool-downs.
- **Telegram UX** with interactive confirm buttons, signal breakdowns, performance stats, auto-trade toggle and emergency stop.
- **Pocket Option client** with pluggable live WebSocket hook and a built-in synthetic data provider so the bot runs end-to-end with **zero external credentials**.
- **SQLAlchemy 2.0 async** persistence (SQLite by default, PostgreSQL / TimescaleDB ready).
- **Docker + docker-compose + Kubernetes** manifests included.
- **Research stack** (PyTorch, transformers, RL, vLLM/Qwen 2.5, etc.) isolated behind `requirements-ml.txt` so the core image stays slim.

---

## Architecture Overview

The system is built as an asynchronous, event-driven Python application. It interfaces with three external boundaries:
1. **Pocket Option WebSocket API:** For real-time market data (candles, prices) and trade execution.
2. **Telegram Bot API:** For user interaction, manual signal requests, and performance reporting.
3. **PostgreSQL / TimescaleDB:** For persisting users, trades, signals, and high-frequency OHLCV candle data.

### Core Subsystems

- **Market Data & Execution (`src.api`):** The `PocketOptionClient` maintains a persistent WebSocket connection. It handles the proprietary SSID handshake, exponential backoff reconnection, and pub-sub message dispatch. A `SyntheticDataProvider` is provided as a fallback for offline testing and backtesting.
- **Agent Swarm (`src.agents`):** The intelligence layer is decoupled into specialized agents that evaluate the same `AgentContext` (candles, indicators, regime) concurrently:
  - **Technical Agent:** Evaluates EMA crossovers, RSI divergence, and MACD momentum.
  - **ML Agent:** Uses pre-trained Random Forest / Gradient Boosting models on engineered features.
  - **Pattern Agent:** Detects candlestick formations (Engulfing, Doji, Pinbar).
  - **Harmonic Agent:** Identifies complex geometric structures (Gartley, Bat, Butterfly).
  - **Regime Agent:** Classifies the market state (Trending, Ranging, Volatile) using Hurst exponent and ADX.
  - **Sentiment Agent:** (Optional) Ingests external news/Twitter sentiment via LLM.
- **Ensemble Aggregator (`src.analysis.ensemble`):** Agents do not trade directly. They emit a `SignalVote` (CALL, PUT, or HOLD) with a confidence score. The `EnsembleAggregator` weights these votes using a Bayesian Beta posterior that tracks each agent's historical accuracy. Agents that perform well gain influence; underperforming agents are decayed.
- **Strategy Rotator & Confluence (`src.analysis`):** Before finalising a signal, the `StrategyRotator` selects an active strategy (Momentum, Mean Reversion, Breakout) based on the current market regime. The `confluence` engine then checks higher timeframes (e.g., M5, M15) to ensure the proposed M1 trade aligns with the macro trend.
- **Risk Management (`src.risk`):** The `RiskManager` is the final gatekeeper. It enforces:
  - **Hard Limits:** Daily loss limits, maximum drawdown, and consecutive loss circuit breakers.
  - **Position Sizing:** A Kelly Criterion sizer dynamically adjusts trade amounts based on the ensemble's confidence and the broker's current payout.

---

## Setup Instructions

### 1. Clone + install

```bash
git clone <your-fork-url> pocket-options-ai-trader
cd pocket-options-ai-trader
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure

```bash
cp .env.example .env
# Edit .env and set at minimum:
#   TELEGRAM_BOT_TOKEN
#   ADMIN_USER_ID
#   OPENAI_API_KEY (optional, enables the LLM sentiment agent)
```

### 3. Run

```bash
python -m src.main
```

The bot will start in **offline/synthetic mode** if no `POCKET_OPTION_SSID` is set — you can still issue `/signal` and `/trade` commands against simulated candles.

---

## Usage Guide (Telegram Commands)

After `/start`, try:

| Command          | Description                                        |
|------------------|----------------------------------------------------|
| `/signal EURUSD_otc` | Generate an AI signal                          |
| `/trade  EURUSD_otc` | Generate + (with confirmation) execute trade   |
| `/auto on`       | Enable autonomous trading                          |
| `/risk 0.02`     | Set risk per trade to 2%                           |
| `/stats`         | Show live performance                              |
| `/status`        | Show system status                                 |
| `/stop`          | Emergency stop (halts trading for the day)         |

---

## Deployment Options

### Deploying with Docker Compose

The easiest way to run the bot is using the provided `docker-compose.yml` file.

1. Build the Docker image:
   ```bash
   docker-compose build
   ```
2. Start the bot in the background:
   ```bash
   docker-compose up -d
   ```
3. View the logs to ensure it started correctly:
   ```bash
   docker-compose logs -f
   ```

The bot will automatically apply any pending database migrations on startup.

### Deploying to Kubernetes

For high availability and scalability, you can deploy the bot to a Kubernetes cluster.

1. Create a Kubernetes Secret for your environment variables:
   ```bash
   kubectl create secret generic omega-secrets --from-env-file=.env
   ```
2. Apply the deployment and service manifests:
   ```bash
   kubectl apply -f k8s/deployment.yaml
   kubectl apply -f k8s/service.yaml
   ```
3. Check the pod status:
   ```bash
   kubectl get pods -l app=omega-trader
   ```

---

## Contributing Guidelines

1. **Implement the live WebSocket handshake.** The `PocketOptionClient._connect_live()` method is intentionally left as a hook — plug in the authenticated SSID handshake against `wss://ws.pocketoption.com/v2` (protocol is undocumented).
2. **Swap SQLite for PostgreSQL/TimescaleDB** — change `DATABASE_URL` to `postgresql+asyncpg://...` and run Alembic migrations (stub in `src/database/migrations`).
3. **Install the research stack** with `pip install -r requirements-ml.txt` for deep-learning agents, MARL training and local LLM inference (Qwen 2.5 via vLLM).
4. **Testing:** Run the test suite with `pytest -q`. The included test suite exercises indicator math, the ensemble aggregator, the risk manager and the end-to-end signal pipeline on the synthetic data provider.

See `TODO.md` for a detailed implementation roadmap for future agents/developers.
