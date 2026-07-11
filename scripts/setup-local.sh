#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FRONTEND_DIR="$ROOT_DIR/frontend"
BACKEND_DIR="$ROOT_DIR/backend"
ENV_FILE="$BACKEND_DIR/.env"

echo "Installing frontend dependencies..."
npm install --prefix "$FRONTEND_DIR"

echo "Installing backend dependencies..."
uv sync --directory "$BACKEND_DIR"

if [[ ! -f "$ENV_FILE" ]]; then
  cat >"$ENV_FILE" <<'EOF'
AWS_REGION=us-east-1
BEDROCK_MODEL_ID=google.gemma-3-27b-it
ENABLE_AGENTCORE_BROWSER=false
EOF
  echo "Created $ENV_FILE with default local settings."
else
  echo "Using existing $ENV_FILE."
fi

echo "Local setup complete."
echo "Start the backend: cd backend && uv run uvicorn app.main:app --reload --port 8000"
echo "Start the frontend: cd frontend && VITE_API_BASE_URL=http://127.0.0.1:8000 npm run dev"
