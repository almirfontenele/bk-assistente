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

# ── Firestore emulator ─────────────────────────────────────────────────────────
# NOTE: we deliberately do NOT track the emulator by the PID captured via $!.
# `gcloud emulators firestore start` re-execs through a Python wrapper, then a
# shell wrapper, then the actual Java process — the original PID is dead long
# before the emulator itself exits, so `kill "$PID"` on it is a no-op. Instead
# we kill by port, and only when this script is the one that started it.
WE_STARTED_FIRESTORE_EMULATOR=""

_port_is_open() {
  # Usage: _port_is_open host port
  (exec 3<>"/dev/tcp/$1/$2") 2>/dev/null
}

_pid_on_port() {
  # Usage: _pid_on_port port
  ss -ltnp 2>/dev/null | awk -v p=":$1" '$4 ~ p"$" { print }' | grep -oP 'pid=\K[0-9]+' | head -n1
}

UVICORN_PID=""
WE_STARTED_STORAGE_EMULATOR=""
STORAGE_CONTAINER_NAME="bk-assistente-fake-gcs"

_stop_all() {
  # Forward the signal to uvicorn explicitly: it's started in the background
  # below, so a TERM/INT sent to this script does not reach it on its own.
  if [ -n "$UVICORN_PID" ] && kill -0 "$UVICORN_PID" 2>/dev/null; then
    echo "[start] Encerrando servidor (pid $UVICORN_PID)..."
    kill "$UVICORN_PID" 2>/dev/null
    wait "$UVICORN_PID" 2>/dev/null
  fi

  if [ -n "$WE_STARTED_FIRESTORE_EMULATOR" ]; then
    local pid
    pid="$(_pid_on_port "$EMULATOR_PORT")"
    if [ -n "$pid" ]; then
      echo "[start] Encerrando emulador do Firestore (pid $pid)..."
      kill "$pid" 2>/dev/null
      for _ in $(seq 1 10); do
        kill -0 "$pid" 2>/dev/null || break
        sleep 1
      done
      kill -9 "$pid" 2>/dev/null
    fi
  fi

  if [ -n "$WE_STARTED_STORAGE_EMULATOR" ]; then
    echo "[start] Encerrando emulador do Storage (container $STORAGE_CONTAINER_NAME)..."
    docker rm -f "$STORAGE_CONTAINER_NAME" >/dev/null 2>&1
  fi
}
trap _stop_all EXIT INT TERM

if [ -n "${FIRESTORE_EMULATOR_HOST:-}" ]; then
  EMULATOR_HOST="${FIRESTORE_EMULATOR_HOST%%:*}"
  EMULATOR_PORT="${FIRESTORE_EMULATOR_HOST##*:}"

  if _port_is_open "$EMULATOR_HOST" "$EMULATOR_PORT"; then
    echo "[start] Emulador do Firestore já rodando em $FIRESTORE_EMULATOR_HOST"
  elif ! command -v gcloud >/dev/null 2>&1; then
    echo "[AVISO] gcloud CLI não encontrado — não foi possível subir o emulador do Firestore."
    echo "[AVISO] Requisições que usam Firestore vão falhar até você iniciá-lo manualmente."
  elif ! command -v java >/dev/null 2>&1; then
    echo "[AVISO] Java (JRE 8+) não encontrado — necessário para o emulador do Firestore."
    echo "[AVISO] Instale com: sudo apt-get install -y default-jre-headless"
  else
    echo "[start] Iniciando emulador do Firestore em $FIRESTORE_EMULATOR_HOST..."
    EMULATOR_LOG="$ROOT/.firestore-emulator.log"
    # gcloud re-execs through several layers (python -> shell -> java), so the
    # PID from $! belongs to a process that exits long before the emulator
    # itself is ready or even alive — don't rely on it, just poll the port.
    gcloud emulators firestore start --host-port="$FIRESTORE_EMULATOR_HOST" \
      > "$EMULATOR_LOG" 2>&1 &
    disown
    WE_STARTED_FIRESTORE_EMULATOR=1

    for _ in $(seq 1 60); do
      _port_is_open "$EMULATOR_HOST" "$EMULATOR_PORT" && break
      sleep 2
    done

    if _port_is_open "$EMULATOR_HOST" "$EMULATOR_PORT"; then
      echo "[start] Emulador do Firestore pronto."
    else
      echo "[ERRO] Emulador do Firestore não respondeu a tempo. Veja $EMULATOR_LOG"
      exit 1
    fi
  fi
fi

# ── Storage emulator ────────────────────────────────────────────────────────
if [ -n "${GCLOUD_STORAGE_EMULATOR_HOST:-}" ]; then
  STORAGE_HOST="${GCLOUD_STORAGE_EMULATOR_HOST#http://}"
  STORAGE_HOST="${STORAGE_HOST#https://}"
  STORAGE_EMULATOR_HOSTNAME="${STORAGE_HOST%%:*}"
  STORAGE_EMULATOR_PORT="${STORAGE_HOST##*:}"
  BUCKET_NAME="${GOOGLE_CLOUD_BUCKET:-local-dev-bucket}"

  if _port_is_open "$STORAGE_EMULATOR_HOSTNAME" "$STORAGE_EMULATOR_PORT"; then
    echo "[start] Emulador do Storage já rodando em $GCLOUD_STORAGE_EMULATOR_HOST"
  elif ! command -v docker >/dev/null 2>&1; then
    echo "[AVISO] Docker não encontrado — não foi possível subir o emulador do Storage."
    echo "[AVISO] Requisições que usam Storage vão falhar até você iniciá-lo manualmente."
  else
    echo "[start] Iniciando emulador do Storage em $GCLOUD_STORAGE_EMULATOR_HOST..."
    docker rm -f "$STORAGE_CONTAINER_NAME" >/dev/null 2>&1 || true
    docker run -d --name "$STORAGE_CONTAINER_NAME" \
      -p "${STORAGE_EMULATOR_PORT}:4443" \
      docker.io/fsouza/fake-gcs-server -scheme http -backend memory \
      -public-host "${STORAGE_EMULATOR_HOSTNAME}:${STORAGE_EMULATOR_PORT}" \
      > "$ROOT/.storage-emulator.log" 2>&1
    WE_STARTED_STORAGE_EMULATOR=1

    for _ in $(seq 1 30); do
      _port_is_open "$STORAGE_EMULATOR_HOSTNAME" "$STORAGE_EMULATOR_PORT" && break
      sleep 1
    done

    if _port_is_open "$STORAGE_EMULATOR_HOSTNAME" "$STORAGE_EMULATOR_PORT"; then
      echo "[start] Emulador do Storage pronto."
      curl -s -o /dev/null -X POST "http://${STORAGE_EMULATOR_HOSTNAME}:${STORAGE_EMULATOR_PORT}/storage/v1/b?project=local-dev-project" \
        -H "Content-Type: application/json" \
        -d "{\"name\": \"${BUCKET_NAME}\"}" || true
    else
      echo "[ERRO] Emulador do Storage não respondeu a tempo. Veja $ROOT/.storage-emulator.log"
      exit 1
    fi
  fi
fi

# ── Servidor ─────────────────────────────────────────────────────────────────
HOST="${APP_HOST:-0.0.0.0}"
PORT="${APP_PORT:-3000}"
LOG_LEVEL="${LOG_LEVEL:-info}"
RELOAD=""
[ "${APP_DEBUG:-false}" = "true" ] && RELOAD="--reload"

echo "[start] Iniciando bk-assistente em http://$HOST:$PORT"
"$VENV/bin/python" -m uvicorn src.main:app \
  --host "$HOST" \
  --port "$PORT" \
  --log-level "${LOG_LEVEL,,}" \
  $RELOAD &
UVICORN_PID=$!
wait "$UVICORN_PID"
