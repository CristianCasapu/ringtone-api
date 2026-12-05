# syntax=docker/dockerfile:1
FROM python:3.13-slim AS base
LABEL ringapi=1 org.opencontainers.image.source="https://github.com/CristianCasapu/ringtone-api"
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.9.30 /uv /usr/local/bin/uv
# YouTube needs a JS runtime for yt-dlp (D-0007)
COPY --from=denoland/deno:bin-2.9.8 /deno /usr/local/bin/deno
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy \
    PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /srv

FROM base AS dev
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project --group dev
ENV HOME=/tmp

FROM base AS runtime
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project --no-dev
COPY app ./app
