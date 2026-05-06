#!/usr/bin/env bash
# ============================================================
# GOAT-RAG Quick Start Script (Local Dev — no Docker needed)
# ============================================================
set -e

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

log() { echo -e "${GREEN}[GOAT-RAG]${NC} $1"; }
warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
err() { echo -e "${RED}[ERROR]${NC} $1"; exit 1; }

echo ""
echo "  🐐 GOAT-RAG — Autonomous Knowledge Intelligence Platform"
echo "  ========================================================="
echo ""

# Check .env
if [ ! -f ".env" ]; then
  warn ".env not found. Copying from .env.example..."
  cp .env.example .env
  warn "⚠️  Please edit .env and add your OPENAI_API_KEY, then rerun."
  exit 1
fi

# Check Python
python3 --version >/dev/null 2>&1 || err "Python 3 is required"

# Check Node
node --version >/dev/null 2>&1 || err "Node.js is required"

# Backend
log "Setting up backend..."
cd backend
if [ ! -d "venv" ]; then
  python3 -m venv venv
  log "Virtual environment created"
fi
source venv/bin/activate
pip install -q --upgrade pip
pip install -q -r requirements.txt
log "Backend dependencies installed"

# Load env
set -a; source ../.env; set +a

# Start backend in background
log "Starting backend on http://localhost:8000 ..."
uvicorn main:app --host 0.0.0.0 --port 8000 --reload &
BACKEND_PID=$!
cd ..

# Frontend
log "Setting up frontend..."
cd frontend
npm install --legacy-peer-deps --silent
log "Frontend dependencies installed"

log "Starting frontend on http://localhost:3000 ..."
npm run dev &
FRONTEND_PID=$!
cd ..

# Wait
echo ""
log "✅ GOAT-RAG is running!"
echo ""
echo "  Frontend:   http://localhost:3000"
echo "  Backend:    http://localhost:8000"
echo "  API Docs:   http://localhost:8000/docs"
echo ""
echo "  Press Ctrl+C to stop."
echo ""

cleanup() {
  log "Stopping services..."
  kill $BACKEND_PID 2>/dev/null || true
  kill $FRONTEND_PID 2>/dev/null || true
  exit 0
}
trap cleanup INT TERM
wait
