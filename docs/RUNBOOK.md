# Project Omega Runbook

This runbook provides operational procedures for managing the Project Omega trading bot in a production environment.

## 1. Daily Operations

### 1.1. Monitoring the Bot

* **Telegram Interface:** The primary interface for monitoring the bot is the Telegram chat. Use the `/status` command to check the bot's health, active agents, and current market regime.
* **Metrics Endpoint:** If `ENABLE_HTTP_SERVER=true`, the bot exposes a Prometheus metrics endpoint at `http://<host>:8080/metrics`. Monitor trade counts, win rates, agent latencies, and API error rates.
* **Logs:** Review the bot's logs for any warnings or errors. The logs are written to the console and can be viewed using `docker-compose logs -f` or `kubectl logs -f <pod-name>`.

### 1.2. Managing Trades

* **Manual Trading:** Use the `/trade <asset>` command to manually request a signal and execute a trade. The bot will evaluate the signal against your risk limits before placing the trade.
* **Auto-Trading:** Use the `/auto on` command to enable autonomous trading. The bot will continuously scan the market for high-confidence signals and execute trades automatically.
* **Emergency Stop:** Use the `/stop` command to immediately halt all trading activity. This will cancel any pending orders and disable auto-trading.

## 2. Troubleshooting

### 2.1. Bot Not Responding

* **Check the Logs:** Review the bot's logs for any errors or exceptions.
* **Check the Telegram Connection:** Ensure the bot is connected to the Telegram API and the `TELEGRAM_BOT_TOKEN` is valid.
* **Check the Pocket Option Connection:** Ensure the bot is connected to the Pocket Option WebSocket API and the `POCKET_OPTION_SSID` is valid.

### 2.2. Trades Not Executing

* **Check Risk Limits:** Ensure the proposed trade does not violate any risk limits (e.g., daily loss limit, maximum drawdown, consecutive loss limit).
* **Check Account Balance:** Ensure you have sufficient funds in your Pocket Option account to cover the trade amount.
* **Check Market Conditions:** Ensure the market is open and the asset is available for trading.

### 2.3. High Error Rates

* **Check the Pocket Option API:** Ensure the Pocket Option API is not experiencing any downtime or rate limiting.
* **Check the Network Connection:** Ensure the server has a stable network connection to the Pocket Option API and the Telegram API.
* **Check the Bot's Configuration:** Ensure the bot's configuration is correct and all required environment variables are set.

## 3. Maintenance

### 3.1. Updating the Bot

* **Pull the Latest Code:** Pull the latest code from the repository.
* **Rebuild the Docker Image:** Rebuild the Docker image using `docker-compose build`.
* **Restart the Bot:** Restart the bot using `docker-compose up -d`.

### 3.2. Database Maintenance

* **Backup the Database:** Regularly backup the database to prevent data loss.
* **Run Migrations:** Run any pending database migrations using `docker-compose exec bot alembic upgrade head`.
* **Vacuum the Database:** Periodically vacuum the database to reclaim disk space and improve performance.
