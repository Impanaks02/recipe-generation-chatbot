#!/usr/bin/env bash
# One-command local runner for the Visual Recipe Assistant.
#
#   ./run.sh          start databases, backend (:8000) and frontend (:5173); Ctrl+C stops the apps
#   ./run.sh down     stop the Docker containers (data is kept)
#   ./run.sh test     run backend, data-pipeline and frontend tests
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"
PY="$BACKEND/.venv/bin/python"

log() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
die() { printf '\033[1;31merror:\033[0m %s\n' "$*" >&2; exit 1; }

check_env_files() {
  [[ -f "$ROOT/.env" ]]     || die "Missing .env - run: cp .env.example .env  (then set POSTGRES_PASSWORD)"
  [[ -f "$BACKEND/.env" ]]  || die "Missing backend/.env - run: cp backend/.env.example backend/.env"
  [[ -f "$FRONTEND/.env" ]] || cp "$FRONTEND/.env.example" "$FRONTEND/.env"
}

ensure_backend_deps() {
  if [[ ! -x "$PY" ]]; then
    log "Creating backend virtualenv"
    "${PYTHON:-python3}" -m venv "$BACKEND/.venv"
    "$PY" -m pip install --upgrade pip
    "$PY" -m pip install -r "$BACKEND/requirements.txt"
  fi
}

ensure_frontend_deps() {
  if [[ ! -d "$FRONTEND/node_modules" ]]; then
    log "Installing frontend dependencies"
    (cd "$FRONTEND" && npm install)
  fi
}

start_infra() {
  docker info >/dev/null 2>&1 || die "Docker is not running - start Docker Desktop first"
  log "Starting PostgreSQL, Redis and Adminer"
  (cd "$ROOT" && docker compose up -d --wait)
}

case "${1:-up}" in
  down)
    (cd "$ROOT" && docker compose stop)
    exit 0
    ;;
  test)
    ensure_backend_deps; ensure_frontend_deps
    log "Backend tests";       (cd "$BACKEND" && "$PY" -m pytest -q tests)
    log "Data-pipeline tests"; (cd "$ROOT/data-pipeline" && "$PY" -m pytest -q tests)
    log "Frontend tests";      (cd "$FRONTEND" && npm test)
    exit 0
    ;;
  up) ;;
  *) die "Unknown command '$1' (use: up | down | test)" ;;
esac

check_env_files
ensure_backend_deps
ensure_frontend_deps
start_infra

log "Applying database migrations"
(cd "$BACKEND" && "$PY" -m alembic upgrade head)

pids=()
cleanup() {
  log "Stopping backend and frontend (containers keep running; './run.sh down' stops them)"
  [[ ${#pids[@]} -gt 0 ]] && kill "${pids[@]}" 2>/dev/null || true
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM

log "Starting backend  -> http://localhost:8000  (docs: /docs)"
(cd "$BACKEND" && exec "$PY" -m uvicorn app.main:app --reload --port 8000) &
pids+=($!)

log "Starting frontend -> http://localhost:5173"
(cd "$FRONTEND" && exec npm run dev) &
pids+=($!)

wait
