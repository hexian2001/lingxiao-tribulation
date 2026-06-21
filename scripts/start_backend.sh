#!/usr/bin/env bash
# 启动后端 uvicorn (端口 8077, 绑 127.0.0.1)。idempotent：pid 已存在且进程活就不重启。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RUN_DIR="$ROOT/.lingxiao_runs"
PID_FILE="$RUN_DIR/backend.pid"
LOG_FILE="$RUN_DIR/backend.log"
mkdir -p "$RUN_DIR"

# pick a venv if present, otherwise system python3
if [[ -x "$ROOT/backend/.venv/bin/python" ]]; then
    PY="$ROOT/backend/.venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
    PY="$(command -v python3)"
else
    PY="$(command -v python)"
fi

# already-running guard
if [[ -f "$PID_FILE" ]]; then
    OLD_PID="$(cat "$PID_FILE" 2>/dev/null || true)"
    if [[ -n "$OLD_PID" ]] && kill -0 "$OLD_PID" 2>/dev/null; then
        echo "[start_backend] already running pid=$OLD_PID (log=$LOG_FILE)"
        exit 0
    fi
    rm -f "$PID_FILE"
fi

cd "$ROOT/backend"

# load .env if present so LLM_BASE_URL / LLM_API_KEY take effect
if [[ -f "$ROOT/backend/.env" ]]; then
    set -a; . "$ROOT/backend/.env"; set +a
elif [[ -f "$ROOT/backend/.env.example" ]]; then
    # fallback: example holds placeholder config
    set -a; . "$ROOT/backend/.env.example"; set +a
fi

export LX_HOST="${LX_HOST:-127.0.0.1}"
export LX_PORT="${LX_PORT:-8077}"

echo "[start_backend] booting uvicorn on ${LX_HOST}:${LX_PORT}"
echo "[start_backend] log -> $LOG_FILE"

# nohup so the daemon survives the parent shell
nohup "$PY" -m uvicorn app.main:app \
    --host "$LX_HOST" --port "$LX_PORT" --log-level info \
    >>"$LOG_FILE" 2>&1 &

NEW_PID=$!
echo "$NEW_PID" >"$PID_FILE"
disown "$NEW_PID" 2>/dev/null || true

# wait up to 10s for /health
for _ in $(seq 1 20); do
    if curl -fsS "http://${LX_HOST}:${LX_PORT}/health" >/dev/null 2>&1; then
        echo "[start_backend] up pid=$NEW_PID"
        exit 0
    fi
    sleep 0.5
done

echo "[start_backend] backend did not become healthy within 10s; tail of log:" >&2
tail -n 40 "$LOG_FILE" >&2 || true
exit 1
