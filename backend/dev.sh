#!/bin/sh
# Dev: carga los secrets locales (root .env, gitignored) y arranca el backend.
# Uso: ./dev.sh   (desde backend/)
set -eu

cd "$(dirname "$0")"
ROOT_DIR="$(cd .. && pwd)"

if [ -f "$ROOT_DIR/.env" ]; then
  set -a
  # shellcheck disable=SC1091
  . "$ROOT_DIR/.env"
  set +a
fi

exec env PYTHONPATH=src uv run uvicorn main:app --reload --port "${PORT:-8000}"
