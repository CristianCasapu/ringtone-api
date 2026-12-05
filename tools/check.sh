#!/usr/bin/env bash
# Poarta unică de verificare. Commit doar dacă iese cu codul 0.
# Rulare:  bash tools/check.sh [secțiune…] > "$LOG" 2>&1; rc=$?   (fără pipe înainte de a citi rc)
# Secțiuni: static, py, docker (+ php, js, e2e, audit din șablon). Fără argumente: static py docker.
# Fiecare unealtă rulează separat; eșecurile se adună și nu se opresc la prima.
# Fiecare secțiune trebuie să rămână sub 10 minute: împarte-o dacă depășește.
set -u
export LC_ALL=C.UTF-8
cd "$(dirname "$0")/.." || exit 2

FAILED=()
RAN=0
step() {                       # step <nume> <comandă…>
  local name="$1"; shift
  RAN=$((RAN + 1))
  printf '\n=== %s ===\n' "$name"
  local t0=$SECONDS
  if "$@"; then
    printf -- '--- OK %s (%ss)\n' "$name" $((SECONDS - t0))
  else
    printf -- '--- EȘEC %s (rc=%s, %ss)\n' "$name" "$?" $((SECONDS - t0))
    FAILED+=("$name")
  fi
}
have() { [ -e "$1" ]; }

# nu_gasi <argumente grep…>: verde doar dacă grep nu găsește nimic (rc=1). Codul 0 (găsit) sau 2 (eroare) înseamnă eșec.
nu_gasi() { grep "$@"; local r=$?; [ $r -eq 1 ] && return 0; [ $r -eq 2 ] && echo "grep a dat eroare (rc=2)"; return 1; }
TEXT_INC=(--include='*.py' --include='*.php' --include='*.ts' --include='*.tsx' --include='*.js' --include='*.vue' --include='*.json' --include='*.md' --include='*.blade.php')
TEXT_EXC=(--exclude-dir=vendor --exclude-dir=node_modules --exclude-dir=dist --exclude-dir=build --exclude-dir=.git --exclude-dir=storage --exclude-dir=.venv --exclude-dir=data --exclude-dir=.superpowers)
diacritice_sedila() { nu_gasi -rnP '[\x{015F}\x{0163}\x{015E}\x{0162}]' "${TEXT_INC[@]}" "${TEXT_EXC[@]}" .; }
ghilimele_ro()      { nu_gasi -rnP '\x{201E}[^\x{201D}"\n]*"' "${TEXT_INC[@]}" --exclude='*.md' "${TEXT_EXC[@]}" .; }
conflicte_merge()   { git grep -nE '^(<<<<<<<|>>>>>>>|=======$)' -- ':!*.md'; local r=$?; [ $r -eq 1 ]; }
secrete_in_git()    { git ls-files | nu_gasi -E '(^|/)\.env$|\.pem$|\.key$|id_rsa'; }

sec_static() {
  step "diacritice-sedila" diacritice_sedila
  step "ghilimele-ro" ghilimele_ro
  step "conflicte-merge" conflicte_merge
  step "fara-secrete-in-git" secrete_in_git
}

sec_py() {
  have pyproject.toml || return 0
  step "ruff-lint" bash tools/dev.sh ruff check .
  step "ruff-format" bash tools/dev.sh ruff format --check .
  step "pytest" bash tools/dev.sh pytest -q -p no:cacheprovider
}

sec_docker() {
  have tools/smoke.sh || return 0
  step "docker-build" sudo -n docker build -q --target runtime -t ringapi:test .
  step "smoke" bash tools/smoke.sh ringapi:test
}

sec_php() {
  have composer.json || return 0
  step "pint" vendor/bin/pint --test
  step "phpstan" vendor/bin/phpstan analyse --no-progress --memory-limit=1G
  step "phpunit" php artisan test --parallel
}

sec_js() {
  have package.json || return 0
  step "tsc" npx --no-install tsc --noEmit
  step "eslint" npx --no-install eslint . --max-warnings=0
  step "vitest" npx --no-install vitest run
  step "build" npm run build --silent
}

sec_e2e() {
  have playwright.config.ts || return 0
  step "playwright" npx --no-install playwright test
}

sec_audit() {
  have composer.lock && step "composer-audit" composer audit --no-interaction
  have package-lock.json && step "npm-audit" npm audit --omit=dev --audit-level=low
  return 0
}

SECTIONS=("$@")
[ ${#SECTIONS[@]} -eq 0 ] && SECTIONS=(static py docker)
for s in "${SECTIONS[@]}"; do
  if declare -F "sec_$s" >/dev/null; then "sec_$s"; else echo "Secțiune necunoscută: $s" >&2; exit 2; fi
done

printf '\n=== REZUMAT: %d pași, %d eșecuri ===\n' "$RAN" "${#FAILED[@]}"
if [ "$RAN" -eq 0 ]; then echo "Niciun pas rulat: o poartă goală nu e verde." >&2; exit 2; fi
if [ ${#FAILED[@]} -gt 0 ]; then printf 'EȘEC: %s\n' "${FAILED[*]}"; exit 1; fi
echo "VERDE"
