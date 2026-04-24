.PHONY: help install install-dev install-ml run test lint format clean docker-build docker-up

help:
	@echo "Project Omega - Make targets"
	@echo "  install       Install core runtime dependencies"
	@echo "  install-dev   Install dev & test dependencies"
	@echo "  install-ml    Install the heavy ML / DL research stack"
	@echo "  run           Run the Telegram bot"
	@echo "  test          Run the test suite"
	@echo "  lint          Run flake8 + mypy"
	@echo "  format        Run black + isort"
	@echo "  clean         Remove caches and build artifacts"
	@echo "  docker-build  Build the Docker image"
	@echo "  docker-up     Start docker-compose stack"

install:
	pip install -r requirements.txt

install-dev:
	pip install -r requirements-dev.txt

install-ml:
	pip install -r requirements-ml.txt

run:
	python -m src.main

test:
	pytest -q

lint:
	flake8 src tests
	mypy src

format:
	isort src tests
	black src tests

clean:
	find . -type d -name "__pycache__" -exec rm -rf {} +
	rm -rf .pytest_cache .mypy_cache htmlcov .coverage build dist

docker-build:
	docker build -t project-omega:latest -f docker/Dockerfile .

docker-up:
	docker compose -f docker/docker-compose.yml up -d
