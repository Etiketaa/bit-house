#!/usr/bin/env bash
# Levanta el generador de presupuestos de Bit House.
set -euo pipefail
cd "$(dirname "$0")"

PUERTO="${PORT:-8010}"
exec .venv/bin/uvicorn backend.app:app --host 127.0.0.1 --port "$PUERTO" "$@"
