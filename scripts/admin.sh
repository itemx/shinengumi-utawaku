#!/bin/bash

set -e

cd "$(dirname "$0")/.."

PORT=5757
URL="http://localhost:$PORT"

if [ ! -d .venv ]; then
  echo "Creating virtual environment..."
  python3 -m venv .venv
fi

source .venv/bin/activate

if ! python -c "import flask" >/dev/null 2>&1; then
  echo "Installing Flask..."
  python -m pip install -q flask
fi

if ! python -c "import dotenv" >/dev/null 2>&1; then
  echo "Installing project requirements..."
  python -m pip install -q -r scripts/requirements.txt
fi

python scripts/admin.py --port "$PORT" &
SERVER_PID=$!
trap 'kill $SERVER_PID 2>/dev/null || true' EXIT INT TERM

sleep 1
if command -v open >/dev/null 2>&1; then
  open "$URL"
elif command -v xdg-open >/dev/null 2>&1; then
  xdg-open "$URL"
else
  echo "Open $URL in your browser."
fi

echo ""
echo "Admin UI running at $URL"
echo "Press Ctrl+C to stop."
wait $SERVER_PID
