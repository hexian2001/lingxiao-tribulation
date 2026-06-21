#!/usr/bin/env bash
# 启动 5 个 benchmark 靶 (sqli/ssti/jwt_idor/lfi/cmdinject)，每个绑 127.0.0.1:710x。
# idempotent：pid 已存在且进程活就不重启。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
RUN_DIR="$ROOT/.lingxiao_runs"
PID_FILE="$RUN_DIR/bench.pid"
LOG_FILE="$RUN_DIR/bench.log"
mkdir -p "$RUN_DIR"

if [[ -x "$ROOT/backend/.venv/bin/python" ]]; then
    PY="$ROOT/backend/.venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
    PY="$(command -v python3)"
else
    PY="$(command -v python)"
fi

if [[ -f "$PID_FILE" ]]; then
    OLD_PID="$(cat "$PID_FILE" 2>/dev/null || true)"
    if [[ -n "$OLD_PID" ]] && kill -0 "$OLD_PID" 2>/dev/null; then
        echo "[start_bench] already running pid=$OLD_PID"
        exit 0
    fi
    rm -f "$PID_FILE"
fi

cd "$ROOT"
echo "[start_bench] booting benchmarks/runner/run_all.py"
echo "[start_bench] log -> $LOG_FILE"

nohup "$PY" benchmarks/runner/run_all.py \
    >>"$LOG_FILE" 2>&1 &

NEW_PID=$!
echo "$NEW_PID" >"$PID_FILE"
disown "$NEW_PID" 2>/dev/null || true

# wait for at least port 7101 (sqli) to answer
for _ in $(seq 1 20); do
    if curl -fsS http://127.0.0.1:7101/ >/dev/null 2>&1; then
        echo "[start_bench] up pid=$NEW_PID"
        exit 0
    fi
    sleep 0.5
done

echo "[start_bench] bench targets did not come up; tail of log:" >&2
tail -n 40 "$LOG_FILE" >&2 || true
exit 1
