# Project Omega Deployment Guide

This guide covers deploying the Project Omega bot to a production environment using Docker Compose or Kubernetes.

## 1. Prerequisites

* A Linux server (Ubuntu 22.04+ recommended) with at least 2GB RAM.
* Docker and Docker Compose installed.
* A Telegram Bot Token (from [@BotFather](https://t.me/botfather)).
* A Pocket Option account (Demo or Live) and its SSID.
* (Optional) A PostgreSQL database if you prefer not to use the default SQLite.

## 2. Configuration

The bot is configured entirely via environment variables. A `.env.example` file is provided in the repository root.

1. Copy the example file:
   ```bash
   cp .env.example .env
   ```
2. Edit `.env` and fill in the required values:
   * `ENVIRONMENT=production`
   * `TELEGRAM_BOT_TOKEN=your_token_here`
   * `ADMIN_USER_ID=your_telegram_id`
   * `ENCRYPTION_KEY=generate_a_32_byte_random_string`
   * `JWT_SECRET=generate_a_random_secret`
   * `POCKET_OPTION_SSID=your_ssid_here` (if `PO_IS_DEMO=false`)

**Note:** The `ENCRYPTION_KEY` and `JWT_SECRET` must be strong, random strings in production. The bot will refuse to start if they are left as defaults.

## 3. Deploying with Docker Compose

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

## 4. Deploying to Kubernetes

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

## 5. Database Migrations

The project uses Alembic for database migrations. When running via Docker Compose, migrations are applied automatically. If you need to run them manually:

```bash
docker-compose exec bot alembic upgrade head
```

To create a new migration after modifying the SQLAlchemy models:

```bash
docker-compose exec bot alembic revision --autogenerate -m "Description of changes"
```

## 6. Monitoring

The bot exposes a Prometheus metrics endpoint at `http://<host>:8080/metrics` (if `ENABLE_HTTP_SERVER=true`). You can configure Prometheus to scrape this endpoint to monitor trade counts, win rates, agent latencies, and API error rates.
