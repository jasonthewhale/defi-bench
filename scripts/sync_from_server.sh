#!/usr/bin/env bash
# Pull the freshest bench DB + transcripts from Lightsail, then regenerate
# frontend/data.json so the dashboard reflects current state.
#
# Default: triggers an inline sample-external on the server first so registered
# external entrants get one fresh equity point. Pass --no-sample to skip.
#
#   ./scripts/sync_from_server.sh           # sample + pull + sync
#   ./scripts/sync_from_server.sh --no-sample
set -euo pipefail
cd "$(dirname "$0")/.."

SERVER="${SERVER:-ubuntu@52.36.109.240}"
KEY="${KEY:-$HOME/Downloads/LightsailDefaultKey-us-west-2.pem}"
SAMPLE=1

for arg in "$@"; do
  case "$arg" in
    --no-sample) SAMPLE=0 ;;
    *) echo "unknown flag: $arg" >&2; exit 2 ;;
  esac
done

if [[ "$SAMPLE" == "1" ]]; then
  echo "→ sampling external models on server..."
  # bash -lc so onchainos lands on PATH (login shell loads ~/.profile)
  ssh -i "$KEY" "$SERVER" "bash -lc 'cd ~/defi-bench && .venv/bin/defi-bench sample-external'" || {
    echo "  (sample failed; continuing with whatever's already in the DB)" >&2
  }
fi

echo "→ pulling data + transcripts..."
ssh -i "$KEY" "$SERVER" "cd ~/defi-bench && tar czf - data transcripts" | tar xzf -

echo "→ regenerating frontend/data.json..."
python3 scripts/sync_frontend.py

echo ""
echo "Done. Reload the dashboard in browser (Cmd+Shift+R) to see latest."
