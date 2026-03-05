#!/bin/bash

# AgentLens - One-command startup script
# First run: installs everything. Subsequent runs: just starts the servers.

set -e

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$PROJECT_ROOT/webapp/backend"
FRONTEND_DIR="$PROJECT_ROOT/webapp/frontend"

echo "🚀 Starting AgentLens"
echo "================================================"

# --- Backend Setup ---
echo ""
echo "📦 Backend (FastAPI)..."
cd "$BACKEND_DIR"

# Create virtual environment if it doesn't exist
if [ ! -d "venv" ]; then
    echo "Creating Python virtual environment..."
    python3 -m venv venv
fi

source venv/bin/activate
export PYTHONPATH="$PROJECT_ROOT:$PYTHONPATH"

# Only install if requirements changed or never installed
REQUIREMENTS_HASH=$(md5 -q requirements.txt 2>/dev/null || md5sum requirements.txt | cut -d' ' -f1)
HASH_FILE="venv/.requirements_hash"

if [ ! -f "$HASH_FILE" ] || [ "$REQUIREMENTS_HASH" != "$(cat "$HASH_FILE")" ]; then
    echo "Installing backend dependencies..."
    pip install -r requirements.txt -q
    echo "$REQUIREMENTS_HASH" > "$HASH_FILE"
else
    echo "Dependencies up to date."
fi

echo "Starting uvicorn server on port 8000..."
uvicorn app.main:app --host 0.0.0.0 --port 8000 &
BACKEND_PID=$!

# --- Frontend Setup ---
echo ""
echo "🎨 Frontend (React + Vite)..."
cd "$FRONTEND_DIR"

# Only npm install if node_modules missing or package-lock changed
LOCK_HASH=$(md5 -q package-lock.json 2>/dev/null || md5sum package-lock.json 2>/dev/null | cut -d' ' -f1 || echo "none")
HASH_FILE="node_modules/.lock_hash"

if [ ! -d "node_modules" ] || [ ! -f "$HASH_FILE" ] || [ "$LOCK_HASH" != "$(cat "$HASH_FILE")" ]; then
    echo "Installing frontend dependencies..."
    npm install
    echo "$LOCK_HASH" > "$HASH_FILE"
else
    echo "Dependencies up to date."
fi

echo "Starting Vite dev server on port 3000..."
npm run dev &
FRONTEND_PID=$!

echo ""
echo "================================================"
echo "✅ AgentLens is running!"
echo ""
echo "   Frontend: http://localhost:3000"
echo "   Backend:  http://localhost:8000"
echo "   API Docs: http://localhost:8000/docs"
echo ""
echo "💡 First time? Run this once for Q4 Platform token fetching:"
echo "   source webapp/backend/venv/bin/activate && playwright install chromium"
echo ""
echo "Press Ctrl+C to stop both servers"
echo "================================================"

trap "echo ''; echo 'Shutting down...'; kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; exit 0" INT
wait
