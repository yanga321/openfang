# Project Omega Security Guide

This document outlines the security architecture and best practices for deploying and operating the Project Omega trading bot.

## 1. Threat Model

The bot operates in a highly sensitive environment, interacting with real financial accounts and executing trades autonomously. The primary threats are:

* **Unauthorized Access:** An attacker gaining access to the Telegram bot, the server, or the database.
* **Data Exfiltration:** An attacker stealing the Pocket Option SSID, API keys, or user trading history.
* **Malicious Code Execution:** An attacker injecting malicious code into the bot's runtime environment.
* **Denial of Service:** An attacker overwhelming the bot with requests, causing it to crash or miss trading opportunities.

## 2. Security Architecture

### 2.1. Authentication & Authorization

* **Telegram Bot:** The bot only responds to users listed in the `ALLOWED_USER_IDS` environment variable. All other messages are ignored.
* **Admin User:** The `ADMIN_USER_ID` has elevated privileges, such as the ability to view system status and manage other users.
* **Pocket Option:** The bot authenticates with Pocket Option using an SSID. This SSID is never logged or exposed in the UI.

### 2.2. Data Protection

* **Encryption at Rest:** Sensitive data, such as API keys and SSIDs, are encrypted in the database using Fernet symmetric encryption. The `ENCRYPTION_KEY` must be a strong, 32-byte random string.
* **Encryption in Transit:** All communication with Pocket Option and Telegram is encrypted using TLS/SSL.
* **Database Security:** The database should be secured with strong passwords and restricted network access. If using PostgreSQL, ensure it is configured to require SSL connections.

### 2.3. Runtime Security

* **Environment Variables:** All configuration is done via environment variables. The `.env` file should be kept secure and never committed to version control.
* **Pydantic Validation:** The `Settings` class uses Pydantic to strictly validate all configuration values at startup. If any value is invalid or missing, the bot will refuse to start.
* **Production Mode:** When `ENVIRONMENT=production`, the bot enforces stricter security checks, such as requiring strong encryption keys and a valid Telegram bot token.

### 2.4. Rate Limiting & Circuit Breakers

* **Rate Limiting:** The bot uses a Redis-backed rate limiter to prevent abuse of the Telegram API and the Pocket Option API.
* **Circuit Breakers:** The `RiskManager` implements circuit breakers to halt trading if the daily loss limit, maximum drawdown, or consecutive loss limit is reached.

## 3. Best Practices

* **Use Strong Passwords:** Ensure all accounts, including the server, database, and Telegram, use strong, unique passwords.
* **Enable Two-Factor Authentication (2FA):** Enable 2FA on your Telegram account and any other relevant services.
* **Keep Software Up to Date:** Regularly update the server OS, Docker, Python, and all dependencies to patch security vulnerabilities.
* **Monitor Logs:** Regularly review the bot's logs for any suspicious activity or errors.
* **Use a Dedicated Server:** Run the bot on a dedicated server or virtual machine to minimize the risk of cross-contamination from other applications.
* **Restrict Network Access:** Use a firewall to restrict network access to the server, only allowing necessary traffic (e.g., SSH, HTTP/HTTPS).
