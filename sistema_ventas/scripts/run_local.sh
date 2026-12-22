#!/usr/bin/env bash
# Levanta los tres microservicios en local (Ctrl+C los detiene a todos).
set -euo pipefail
cd "$(dirname "$0")/.."
: "${DATABASE_URL:?defina DATABASE_URL}" "${DATOS_API_KEY:?}" "${ANALISIS_API_KEY:?}" "${VISUALIZACION_API_KEY:?}"
export DATOS_URL="${DATOS_URL:-http://localhost:8001}" ANALISIS_URL="${ANALISIS_URL:-http://localhost:8002}"

trap 'kill 0' EXIT
(cd datos         && uvicorn app.main:app --port 8001) &
(cd analisis      && uvicorn app.main:app --port 8002) &
(cd visualizacion && uvicorn app.main:app --port 8003) &
wait
