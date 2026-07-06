#!/bin/bash
# Start both the backend and the frontend for local development.
#
# Usage:   ./run.sh
#
# The first time you run this it sets up everything for you. After that it
# just starts the two servers. Press Ctrl+C to stop them both.

set -e
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# --- Check for the API key --------------------------------------------------
if [ ! -f "$SCRIPT_DIR/backend/.env" ]; then
  echo "==> No backend/.env found."
  echo "    Copy the example and add your Anthropic API key:"
  echo "        cp backend/.env.example backend/.env"
  echo "    then open backend/.env and set ANTHROPIC_API_KEY."
  exit 1
fi

# --- Backend setup (first run only) -----------------------------------------
cd "$SCRIPT_DIR/backend"
if [ ! -d "venv" ]; then
  echo "==> Setting up the backend (one-time)..."
  python3 -m venv venv
  # shellcheck disable=SC1091
  source venv/bin/activate
  pip install --quiet --upgrade pip
  pip install --quiet -r requirements.txt
else
  # shellcheck disable=SC1091
  source venv/bin/activate
fi

echo "==> Starting backend on http://localhost:8000"
uvicorn main:app --host 0.0.0.0 --port 8000 --reload &
BACKEND_PID=$!

# --- Frontend setup (first run only) ----------------------------------------
cd "$SCRIPT_DIR/frontend"
if [ ! -d "node_modules" ]; then
  echo "==> Setting up the frontend (one-time)..."
  npm install --silent
fi

echo "==> Starting frontend on http://localhost:5173"
npm run dev &
FRONTEND_PID=$!

echo ""
echo "======================================================"
echo "  Open http://localhost:5173 in your browser."
echo "  Press Ctrl+C here to stop everything."
echo "======================================================"

trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; exit" INT TERM
wait
