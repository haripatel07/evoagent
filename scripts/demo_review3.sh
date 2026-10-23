#!/usr/bin/env bash
# Review 3 demo launcher.
#
# Starts the read-only evidence dashboard (8765) and the live ConfigRouter demo
# (8770), loading GROQ_API_KEY from .env when present. Ctrl+C stops both.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [ -f .env ]; then
  set -a
  # shellcheck disable=SC1091
  . ./.env
  set +a
fi

if [ -z "${GROQ_API_KEY:-}" ]; then
  echo "warning: GROQ_API_KEY is not set; live model calls will fail." >&2
  echo "         Benchmark replay (CACHED REPLAY) and the dashboard still work." >&2
fi

if [ ! -f frontend/dist/index.html ]; then
  echo "frontend/dist missing; building..." >&2
  npm --prefix frontend run build
fi

pids=()
cleanup() {
  for pid in "${pids[@]:-}"; do
    kill "$pid" 2>/dev/null || true
  done
}
trap cleanup EXIT INT TERM

.venv/bin/python -m evoagent.dashboard.api_server &
pids+=("$!")

.venv/bin/python -m evoagent.routing.demo_app &
pids+=("$!")

sleep 3
echo
echo "Evidence dashboard : http://localhost:8765/#/router"
echo "Live demo          : http://localhost:8770"
echo "Press Ctrl+C to stop both."
wait
