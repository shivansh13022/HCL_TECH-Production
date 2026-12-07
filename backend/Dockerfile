FROM python:3.12-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

ENV PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    PORT=8080 \
    HF_HOME=/app/data/models \
    HF_HUB_CACHE=/app/data/models/hub \
    UV_CACHE_DIR=/tmp/uv-cache \
    PIP_CACHE_DIR=/tmp/pip-cache

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY app ./app
RUN mkdir -p /app/data

EXPOSE 8080

# Cloud Run & Railway inject PORT; shell form is required for ${PORT} expansion.
CMD uv run uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8080}"
