#!/bin/bash

# AgentLens - One-command startup script
# Installs all dependencies and starts both backend + frontend servers

set -e

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "🚀 Starting AgentLens"
echo "================================================"

# --- Backend ---
echo ""
echo "📦 Setting up Backend (FastAPI)..."
cd "$PROJECT_ROOT/webapp/backend"

# Create virtual environment if it doesn't exist
if [ ! -d "venv" ]; then
    echo "Creating Python virtual environment..."
    python3 -m venv venv
fi

# Activate virtual environment
source venv/bin/activate

# Install dependencies
echo "Installing backend dependencies..."
pip install -r requirements.txt -q

# Add project root to PYTHONPATH for imports
export PYTHONPATH="$PROJECT_ROOT:$PYTHONPATH"

# Start backend in background
echo "Starting uvicorn server on port 8000..."
uvicorn app.main:app --host 0.0.0.0 --port 8000 &
BACKEND_PID=$!

# --- Frontend ---
echo ""
echo "🎨 Setting up Frontend (React + Vite)..."
cd "$PROJECT_ROOT/webapp/frontend"

# Install dependencies if needed
if [ ! -d "node_modules" ]; then
    echo "Installing frontend dependencies..."
    npm install
fi

# Start frontend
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

# Wait for Ctrl+C
trap "echo ''; echo 'Shutting down...'; kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; exit 0" INT

# Keep script running
wait
