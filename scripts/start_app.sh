#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

PYTHON_BIN="${PYTHON_BIN:-python3}"
if [ -x ".venv/bin/python" ]; then
  PYTHON_BIN=".venv/bin/python"
fi

HOST="${APP_HOST:-127.0.0.1}"
PORT="${APP_PORT:-8787}"

mkdir -p logs data

if [ -f ".agent.pid" ] && kill -0 "$(cat .agent.pid)" 2>/dev/null; then
  echo "Technology Blog Agent is already running with PID $(cat .agent.pid)."
  exit 0
fi

nohup "$PYTHON_BIN" -u -m finance_blog_agent app --host "$HOST" --port "$PORT" > logs/app.log 2>&1 &
echo "$!" > .agent.pid

sleep 1
if ! kill -0 "$(cat .agent.pid)" 2>/dev/null; then
  echo "Technology Blog Agent failed to start. Log output:"
  cat logs/app.log
  rm -f .agent.pid
  exit 1
fi

echo "Technology Blog Agent started at http://$HOST:$PORT"
echo "PID: $(cat .agent.pid)"
echo "Logs: $ROOT_DIR/logs/app.log"
