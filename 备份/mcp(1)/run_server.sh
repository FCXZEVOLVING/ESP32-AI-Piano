#!/bin/bash
# ───────────────────────────────────────────────────────────────────
# ESP32-Auto-Pilot MCP Server Launcher (Linux/macOS)
#
# Usage:
#   ./run_server.sh
#   ESP_PORT=/dev/ttyUSB1 ./run_server.sh
# ───────────────────────────────────────────────────────────────────
set -e

cd "$(dirname "$0")"

# Activate virtual environment if it exists
if [ -f venv/bin/activate ]; then
    source venv/bin/activate
elif [ -f ../venv/bin/activate ]; then
    source ../venv/bin/activate
elif [ -f .venv/bin/activate ]; then
    source .venv/bin/activate
fi

# Load .env file if it exists
if [ -f .env ]; then
    export $(grep -v '^#' .env | grep -v '^$' | xargs)
fi

echo "🚀 Starting ESP32-Auto-Pilot MCP Server..."
echo "   Port:    ${ESP_PORT:-/dev/ttyUSB0}"
echo "   Project: ${PROJECT_PATH:-..}"
echo ""

exec python server.py
