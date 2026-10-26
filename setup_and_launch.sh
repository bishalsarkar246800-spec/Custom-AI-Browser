#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

echo "=== Custom Local-AI Web Browser Launcher ==="

# 1. Create isolated virtual environment if missing
if [ ! -d "venv" ]; then
  echo "[1/4] Creating Python virtual environment in ./venv ..."
  python3 -m venv venv
fi

# 2. Activate and verify dependencies
echo "[2/4] Checking Python dependencies inside ./venv ..."
./venv/bin/python -m pip install --upgrade pip --quiet
./venv/bin/pip install -r requirements.txt --quiet

# 3. Check local Ollama availability (non-fatal)
echo "[3/4] Checking local Ollama server (http://localhost:11434) ..."
if curl -sf http://localhost:11434/api/tags >/dev/null 2>&1; then
  echo "  -> Ollama is running and ready."
else
  echo "  -> Notice: Ollama is not running (browser will launch with offline AI status)."
  echo "     To enable local AI chat, run 'ollama serve' and pull a model (e.g. 'ollama pull llama3.2')."
fi

# 4. Launch browser
echo "[4/4] Starting Custom AI Browser ..."
exec ./venv/bin/python src/main.py
