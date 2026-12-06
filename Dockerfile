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
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-install-project --group dev
ENV HOME=/tmp

FROM base AS runtime
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-install-project --no-dev
# Modelul Demucs (htdemucs, ~81 MB) se descarcă la build, nu la prima cerere.
ENV TORCH_HOME=/opt/torch
RUN python -c "from demucs.pretrained import get_model; get_model('htdemucs')" && chmod -R a+rX /opt/torch
COPY app ./app
RUN useradd -r -u 1000 -m ringapi && mkdir -p /data && chown ringapi /data
ENV DATA_DIR=/data APP_PORT=8790 NUMBA_CACHE_DIR=/tmp/numba HOME=/home/ringapi
USER ringapi
VOLUME /data
EXPOSE 8790
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s \
  CMD python -c "import os,urllib.request;urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"APP_PORT\",\"8790\")}/api/v1/health',timeout=4)"
CMD ["python", "-m", "app.main"]
