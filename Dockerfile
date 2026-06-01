# syntax=docker/dockerfile:1.7
FROM --platform=linux/arm64 python:3.11-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    PATH="/root/.local/bin:${PATH}"

WORKDIR /app

RUN apt-get update \
 && apt-get install -y --no-install-recommends curl ca-certificates build-essential \
 && rm -rf /var/lib/apt/lists/*

# uv for fast dependency install
RUN curl -LsSf https://astral.sh/uv/install.sh | sh

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY tradingagents ./tradingagents
COPY cli ./cli
COPY web ./web

# Cloud-mode defaults; overridden by Fargate task env vars at runtime.
ENV TRADINGAGENTS_STORAGE=cloud \
    TRADINGAGENTS_WEB_RELOAD=0

EXPOSE 8000

CMD ["uv", "run", "uvicorn", "web.backend.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
