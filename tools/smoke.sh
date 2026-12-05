#!/usr/bin/env bash
# Smoke test on the real runtime image. Usage: bash tools/smoke.sh <image>
# Exit: 0 ok, 1 failed, 2 cannot run (port busy).
set -uo pipefail
cd "$(dirname "$0")/.."
IMG="${1:-ringapi:test}"
PORT=18790
NAME=ringapi-test
D="sudo -n docker"
if ss -ltn | awk '{print $4}' | grep -qE "[:.]$PORT$"; then echo "port $PORT busy"; exit 2; fi
cleanup() { $D rm -f "$NAME" >/dev/null 2>&1; $D rm -f "$NAME-notoken" >/dev/null 2>&1; }
trap cleanup EXIT
cleanup
TOKEN=$(head -c 24 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 32)
$D run -d --name "$NAME" --label ringapi=1 -p 127.0.0.1:$PORT:8790 -e API_TOKEN="$TOKEN" "$IMG" >/dev/null || exit 1
fail() { echo "SMOKE FAIL: $*"; $D logs --tail 30 "$NAME"; exit 1; }
for _ in $(seq 60); do
  curl -fsS "http://127.0.0.1:$PORT/api/v1/health" >/dev/null 2>&1 && break
  sleep 1
done
H=$(curl -fsS "http://127.0.0.1:$PORT/api/v1/health") || fail "health not reachable"
WANT=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' app/__init__.py)
GOT=$(printf '%s' "$H" | python3 -c 'import sys,json;print(json.load(sys.stdin)["version"])')
[ "$GOT" = "$WANT" ] || fail "version in container ($GOT) != code ($WANT)"
C=$(curl -s -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/api/v1/jobs/x")
[ "$C" = 401 ] || fail "no token → $C (want 401)"
B=$(curl -s -H "Authorization: Bearer $TOKEN" "http://127.0.0.1:$PORT/api/v1/jobs/ffffffffffff")
printf '%s' "$B" | grep -q '"JOB_NOT_FOUND"' || fail "unknown job → $B"
$D exec "$NAME" sh -c 'ffmpeg -version >/dev/null && deno --version >/dev/null && test -w /data' || fail "ffmpeg/deno/data"
[ "$($D exec "$NAME" id -u)" = 1000 ] || fail "container must not run as root"
$D run --name "$NAME-notoken" --label ringapi=1 "$IMG" >/dev/null 2>&1
RC=$($D inspect -f '{{.State.ExitCode}}' "$NAME-notoken")
[ "$RC" = 2 ] || fail "start without API_TOKEN exit=$RC (want 2)"
echo "SMOKE OK (version $GOT)"
