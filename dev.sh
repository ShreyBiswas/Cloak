#!/usr/bin/env bash
# Start both the Python API server and Next.js frontend for development.
# Usage: ./dev.sh

set -e

export PATH="$HOME/.local/bin:$PATH"

cleanup() {
    echo ""
    echo "Shutting down..."
    kill $API_PID $FRONTEND_PID 2>/dev/null
    wait $API_PID $FRONTEND_PID 2>/dev/null
    echo "Done."
}
trap cleanup EXIT INT TERM

ROOT="$(cd "$(dirname "$0")" && pwd)"

# Start Python API server (port 8000)
echo "Starting API server on http://localhost:8000 ..."
cd "$ROOT"
uv run uvicorn api_server:app --reload --port 8000 &
API_PID=$!

# Start Next.js frontend (port 3000)
echo "Starting frontend on http://localhost:3000 ..."
cd "$ROOT/demo/frontend"
npm run dev &
FRONTEND_PID=$!

echo ""
echo "  API server:  http://localhost:8000"
echo "  Frontend:    http://localhost:3000"
echo ""
echo "Press Ctrl+C to stop both."

wait
