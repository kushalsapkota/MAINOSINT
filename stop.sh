#!/usr/bin/env bash
# Stop the OSINT platform cleanly.
#
# NOTE: we kill by the LISTENING PID on the port — never `pkill -f "python main.py"`,
# because this script's own argv contains that string and pkill would kill the
# killer before it acts. (See deploy notes.)
set -euo pipefail
PORT="${OSINT_PORT:-8000}"

PID="$(ss -ltnp 2>/dev/null | grep ":$PORT " | grep -o 'pid=[0-9]*' | head -1 | cut -d= -f2 || true)"
if [ -z "$PID" ]; then
  echo "Nothing listening on port $PORT — server not running."
  exit 0
fi

echo "Stopping OSINT server (pid $PID on port $PORT)…"
kill "$PID" 2>/dev/null || true
for _ in $(seq 1 15); do ss -ltn 2>/dev/null | grep -q ":$PORT " || break; sleep 1; done
if ss -ltn 2>/dev/null | grep -q ":$PORT "; then
  echo "Still up after SIGTERM — sending SIGKILL."
  kill -9 "$PID" 2>/dev/null || true
fi
echo "Stopped."
