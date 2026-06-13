#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [ ! -f ".agent.pid" ]; then
  echo "Technology Blog Agent is not running."
  exit 0
fi

PID="$(cat .agent.pid)"
if kill -0 "$PID" 2>/dev/null; then
  kill "$PID"
  echo "Stopped Technology Blog Agent PID $PID."
else
  echo "No running process found for PID $PID."
fi

rm -f .agent.pid
