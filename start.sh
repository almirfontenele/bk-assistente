#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
VENV="$ROOT/.venv"
ENV_FILE="$ROOT/.env.local"

# ── Virtualenv ───────────────────────────────────────────────────────────────
if [ ! -d "$VENV" ]; then
  echo "[start] Criando virtualenv..."
  python3 -m venv "$VENV"
fi

echo "[start] Instalando dependências..."
"$VENV/bin/pip" install -q -r "$ROOT/requirements.txt"

# ── Variáveis de ambiente ─────────────────────────────────────────────────────
if [ -f "$ENV_FILE" ]; then
  echo "[start] Carregando $ENV_FILE"
  set -a && source "$ENV_FILE" && set +a
else
  echo "[AVISO] $ENV_FILE não encontrado — usando variáveis de ambiente existentes"
fi

# ── Servidor ─────────────────────────────────────────────────────────────────
HOST="${APP_HOST:-0.0.0.0}"
PORT="${APP_PORT:-3000}"
LOG_LEVEL="${LOG_LEVEL:-info}"
RELOAD=""
[ "${APP_DEBUG:-false}" = "true" ] && RELOAD="--reload"

echo "[start] Iniciando bk-assistente em http://$HOST:$PORT"
exec "$VENV/bin/python" -m uvicorn src.main:app \
  --host "$HOST" \
  --port "$PORT" \
  --log-level "${LOG_LEVEL,,}" \
  $RELOAD
