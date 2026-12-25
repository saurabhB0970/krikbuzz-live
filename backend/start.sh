#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")"

echo "[krikbuzz] Running database migrations..."
python manage.py migrate --noinput

echo "[krikbuzz] Collecting static files..."
python manage.py collectstatic --noinput

echo "[krikbuzz] Seeding admin/fan accounts and demo match (idempotent)..."
python manage.py seed_krikbuzz

PORT="${PORT:-8000}"

# If REDIS_URL is configured AND RUN_SIMULATOR_PROCESS=true, run simulator as a
# separate supervised process sharing the Redis channel layer.
# Otherwise, asgi.py starts the simulator daemon thread inside Daphne when RUN_SIMULATOR=true
# (so single-container free tiers work even without Redis).
SIM_PID=""
cleanup() {
  if [ -n "${SIM_PID}" ]; then
    echo "[krikbuzz] Stopping simulator PID ${SIM_PID}..."
    kill "${SIM_PID}" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

if [ "${RUN_SIMULATOR_PROCESS:-false}" = "true" ] && [ -n "${REDIS_URL:-}" ]; then
  echo "[krikbuzz] Starting external simulator process..."
  python manage.py run_simulator &
  SIM_PID=$!
fi

echo "[krikbuzz] Starting Daphne ASGI server on 0.0.0.0:${PORT}..."
exec daphne -b 0.0.0.0 -p "${PORT}" --access-log - krikbuzz.asgi:application
