# Project Omega Testing Guide

This document outlines the testing strategy and procedures for Project Omega.

## 1. Testing Strategy

The project uses a comprehensive testing strategy that includes unit tests, integration tests, and end-to-end (E2E) tests. The goal is to ensure the bot's core logic, risk management, and external integrations are robust and reliable.

### 1.1. Unit Tests

Unit tests focus on individual components, such as the `RiskManager`, `EnsembleAggregator`, and `StrategyRotator`. They use synthetic data and mock dependencies to isolate the component under test.

### 1.2. Integration Tests

Integration tests verify the interaction between multiple components, such as the `MasterCoordinator` and the `PocketOptionClient`. They use a mix of synthetic data and real API calls (where appropriate) to ensure the components work together correctly.

### 1.3. End-to-End (E2E) Tests

E2E tests simulate a complete user workflow, from requesting a signal via Telegram to executing a trade and receiving a performance report. They use a dedicated test environment and a test Telegram bot to ensure the entire system functions as expected.

## 2. Running Tests

The project uses `pytest` as the primary testing framework. All tests are located in the `tests/` directory.

### 2.1. Running All Tests

To run all tests, execute the following command from the project root:

```bash
python -m pytest
```

### 2.2. Running Specific Tests

To run a specific test file or directory, pass the path to `pytest`:

```bash
python -m pytest tests/unit/test_risk_manager.py
```

### 2.3. Test Coverage

To generate a test coverage report, use the `pytest-cov` plugin:

```bash
python -m pytest --cov=src tests/
```

## 3. Test Environment

The test environment is configured via the `tests/conftest.py` file. It sets up a SQLite database, mock environment variables, and synthetic data providers for use in tests.

### 3.1. Synthetic Data

The `SyntheticDataProvider` generates realistic OHLCV candle data for use in tests. This allows you to test the bot's logic without relying on a live connection to the Pocket Option API.

### 3.2. Mock Dependencies

The `tests/conftest.py` file provides mock implementations of external dependencies, such as the Telegram API and the Pocket Option API. This ensures tests are fast, deterministic, and do not require external services to be available.
