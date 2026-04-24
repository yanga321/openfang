# --------------------------------------------------------------
# Project Omega - production image (baseline runtime)
# --------------------------------------------------------------
FROM python:3.11-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential \
        gcc \
        libpq-dev \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --upgrade pip \
    && pip install -r requirements.txt

COPY . /app

# Create non-root user
RUN useradd -u 1000 -m omega && chown -R omega /app
USER omega

ENV PYTHONPATH=/app

CMD ["python", "-m", "src.main"]
