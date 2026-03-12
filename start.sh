#!/bin/bash

# AgentLens - One-command startup script
# First run: installs everything. Subsequent runs: just starts the servers.

set -e

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$PROJECT_ROOT/webapp/backend"
FRONTEND_DIR="$PROJECT_ROOT/webapp/frontend"

echo "🚀 Starting AgentLens"
echo "================================================"

# --- Kill any existing AgentLens processes ---
EXISTING_BACKEND=$(pgrep -f "uvicorn app.main:app" 2>/dev/null || true)
EXISTING_FRONTEND=$(pgrep -f "vite.*--port 3000\|vite serve" 2>/dev/null || true)
if [ -n "$EXISTING_BACKEND" ] || [ -n "$EXISTING_FRONTEND" ]; then
    echo "🧹 Stopping existing AgentLens processes..."
    [ -n "$EXISTING_BACKEND" ] && kill $EXISTING_BACKEND 2>/dev/null && echo "   Killed backend (PID: $EXISTING_BACKEND)"
    [ -n "$EXISTING_FRONTEND" ] && kill $EXISTING_FRONTEND 2>/dev/null && echo "   Killed frontend (PID: $EXISTING_FRONTEND)"
    sleep 1
fi

# --- Sample File Setup ---
SAMPLE_DIR="$PROJECT_ROOT/sample"
SAMPLE_FILE="$SAMPLE_DIR/sample-prompts.csv"

if [ ! -f "$SAMPLE_FILE" ]; then
    echo ""
    echo "📄 Creating sample prompts file..."
    mkdir -p "$SAMPLE_DIR"
    cat > "$SAMPLE_FILE" << 'SAMPLEEOF'
Prompt,Judge-Criteria,FilePath
What is the LTM Revenue Growth Rate of Nvidia from Q2 2025?,Qagent must provide the requested info,
What is the Price-to-Book (P/B) of Nvidia?,Qagent must provide the requested info,
Who are my top 5 shareholders? Rank them by current position and provide the as-of date.,Qagent must provide the requested info,
Compare my gross margin to my peer average and perform a gap analysis.,Qagent must provide the requested info,
"Can you answer below questions about the file:
1. What is the total revenue of NVIDIA?
2. What is the data center revenue for Nvidia?",Qagent must provide the requested info,Y
SAMPLEEOF
    echo "Sample CSV created at: sample/sample-prompts.csv"
fi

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

if [ "$1" = "--debug" ]; then
    echo "Starting uvicorn server on port 8000 (debug mode: reload + verbose logging)..."
    uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --log-level debug &
else
    echo "Starting uvicorn server on port 8000..."
    uvicorn app.main:app --host 0.0.0.0 --port 8000 &
fi
BACKEND_PID=$!

# Wait for backend to be ready before starting frontend (avoids proxy ECONNREFUSED errors)
echo "Waiting for backend to be ready..."
for i in $(seq 1 30); do
    if curl -s http://localhost:8000/docs > /dev/null 2>&1; then
        echo "Backend is ready."
        break
    fi
    if [ "$i" -eq 30 ]; then
        echo "⚠️  Backend did not respond in time, starting frontend anyway..."
    fi
    sleep 0.3
done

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
