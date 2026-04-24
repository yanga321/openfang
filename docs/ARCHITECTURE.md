# Project Omega Architecture

Project Omega is a high-frequency, multi-agent binary options trading bot designed specifically for the Pocket Option platform. It uses a swarm of specialized AI agents, a Bayesian-weighted ensemble aggregator, and a strict risk-management gatekeeper to execute trades autonomously or via Telegram signals.

## 1. High-Level System Context

The system is built as an asynchronous, event-driven Python application. It interfaces with three external boundaries:

1. **Pocket Option WebSocket API:** For real-time market data (candles, prices) and trade execution.
2. **Telegram Bot API:** For user interaction, manual signal requests, and performance reporting.
3. **PostgreSQL / TimescaleDB:** For persisting users, trades, signals, and high-frequency OHLCV candle data.

## 2. Core Subsystems

### 2.1. Market Data & Execution (`src.api`)
The `PocketOptionClient` maintains a persistent WebSocket connection. It handles the proprietary SSID handshake, exponential backoff reconnection, and pub-sub message dispatch. A `SyntheticDataProvider` is provided as a fallback for offline testing and backtesting.

### 2.2. Agent Swarm (`src.agents`)
The intelligence layer is decoupled into specialized agents that evaluate the same `AgentContext` (candles, indicators, regime) concurrently:
* **Technical Agent:** Evaluates EMA crossovers, RSI divergence, and MACD momentum.
* **ML Agent:** Uses pre-trained Random Forest / Gradient Boosting models on engineered features.
* **Pattern Agent:** Detects candlestick formations (Engulfing, Doji, Pinbar).
* **Harmonic Agent:** Identifies complex geometric structures (Gartley, Bat, Butterfly).
* **Regime Agent:** Classifies the market state (Trending, Ranging, Volatile) using Hurst exponent and ADX.
* **Sentiment Agent:** (Optional) Ingests external news/Twitter sentiment via LLM.

### 2.3. Ensemble Aggregator (`src.analysis.ensemble`)
Agents do not trade directly. They emit a `SignalVote` (CALL, PUT, or HOLD) with a confidence score. The `EnsembleAggregator` weights these votes using a Bayesian Beta posterior that tracks each agent's historical accuracy. Agents that perform well gain influence; underperforming agents are decayed.

### 2.4. Strategy Rotator & Confluence (`src.analysis`)
Before finalising a signal, the `StrategyRotator` selects an active strategy (Momentum, Mean Reversion, Breakout) based on the current market regime. The `confluence` engine then checks higher timeframes (e.g., M5, M15) to ensure the proposed M1 trade aligns with the macro trend.

### 2.5. Risk Management (`src.risk`)
The `RiskManager` is the final gatekeeper. It enforces:
* **Hard Limits:** Daily loss limits, maximum drawdown, and consecutive loss circuit breakers.
* **Position Sizing:** A Kelly Criterion sizer dynamically adjusts trade amounts based on the ensemble's confidence and the broker's current payout.

## 3. Data Flow: Signal Generation

1. User requests a signal via Telegram (`/signal EURUSD_otc`).
2. `MasterCoordinator` fetches the last 200 candles from the `PocketOptionClient`.
3. `IndicatorEngine` computes the shared technical bundle (EMA, RSI, ATR, Bollinger Bands).
4. `MasterCoordinator` fans out the context to all active agents via `asyncio.gather`.
5. Agents return their votes.
6. `EnsembleAggregator` computes the weighted consensus direction and confidence.
7. `StrategyRotator` and `confluence` engine apply regime-specific biases and HTF alignment.
8. `RiskManager` evaluates the signal against the user's equity curve and approves/rejects the trade.
9. If approved (and auto-trade is on), `OrderManager` dispatches the trade to the broker.

## 4. Observability & Testing

* **Metrics:** A Prometheus `/metrics` endpoint exposes trade counts, win rates, agent latencies, and API error rates.
* **Backtesting:** An event-driven `Backtester` replays historical candles through the exact same `MasterCoordinator` used in production, ensuring zero train-test leakage.
* **Walk-Forward Evaluation:** The `walk_forward` module splits history into rolling train/test windows to validate strategy robustness across changing market regimes.
