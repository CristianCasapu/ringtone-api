#!/usr/bin/env bash
# Rulează o comandă în containerul de dezvoltare (gazda nu are ffmpeg).
# Utilizare: bash tools/dev.sh pytest -q        |  bash tools/dev.sh lock  (regenerează uv.lock)
set -euo pipefail
cd "$(dirname "$0")/.."
IMG=ringapi-dev:local
if [ "${1:-}" = lock ]; then
  exec sudo -n docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$PWD":/srv -w /srv \
    ghcr.io/astral-sh/uv:python3.13-bookworm-slim uv lock
fi
built=$(sudo -n docker image inspect -f '{{.Created}}' "$IMG" 2>/dev/null || echo "")
need=0
if [ -z "$built" ]; then need=1
else
  t_img=$(date -d "$built" +%s)
  for f in pyproject.toml uv.lock Dockerfile; do
    [ "$(stat -c %Y "$f")" -gt "$t_img" ] && need=1
  done
fi
if [ $need -eq 1 ]; then
  sudo -n docker build -q --target dev -t "$IMG" . >/dev/null
fi
exec sudo -n docker run --rm --user "$(id -u):$(id -g)" -v "$PWD":/srv -w /srv \
  -e PYTHONDONTWRITEBYTECODE=1 -e RUFF_CACHE_DIR=/tmp/ruff "$IMG" "$@"
