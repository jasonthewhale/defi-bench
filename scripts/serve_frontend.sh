#!/usr/bin/env bash
# Serve the DeFi Arena dashboard via the unified backend (static + /api).
# Resolves project root from script location so cwd doesn't matter.
set -euo pipefail
cd "$(dirname "$0")/.."
PORT="${1:-8000}"
PYTHON="${PYTHON:-.venv/bin/python}"
[[ -x "$PYTHON" ]] || PYTHON=python3
echo "→ http://localhost:${PORT}/"
exec "$PYTHON" -m defi_bench.server --port "${PORT}"
