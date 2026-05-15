"""Write frontend/data.json from bench.sqlite + transcripts.

Legacy laptop workflow. Once the unified server (defi_bench.server) is
deployed, the dashboard fetches /api/data live and this script is only
needed for offline previews or to seed a static asset.

The data-building logic lives in defi_bench.export — this script is just
a thin wrapper that runs the legacy backfills, calls build_data, and
writes the result to disk.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from defi_bench.export import build_data, migrate_legacy_data

DB_PATH = ROOT / "data" / "bench.sqlite"
MODELS_JSON = ROOT / "frontend" / "models.json"
TRANSCRIPTS_DIR = ROOT / "transcripts"
OUT_PATH = ROOT / "frontend" / "data.json"


def main() -> None:
    if not DB_PATH.exists():
        raise SystemExit(f"db not found: {DB_PATH} — run defi-bench first")

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        counts = migrate_legacy_data(conn, TRANSCRIPTS_DIR)
        if counts["backfilled_positions"]:
            print(f"backfilled positions for {counts['backfilled_positions']} epoch(s) from transcripts")
        if counts["repriced_metrics"]:
            print(f"recomputed total_value_usd for {counts['repriced_metrics']} epoch(s) (total wallet - gas)")
    finally:
        conn.close()

    out = build_data(DB_PATH, MODELS_JSON, TRANSCRIPTS_DIR)
    OUT_PATH.write_text(json.dumps(out, indent=2, default=str))

    print(
        f"wrote {OUT_PATH.relative_to(ROOT)}: "
        f"{len(out['MODELS'])} models, "
        f"{sum(len(v) for v in out['SERIES'].values())} epochs, "
        f"{sum(len(v) for v in out['POSITIONS'].values())} positions, "
        f"{len(out['PROTOCOLS_EXTRA'])} synthesized protocols, "
        f"{len(out['ACTIVITY'])} activity items, "
        f"extent {out['DATA_EXTENT_MS'] / 1000:.0f}s"
    )


if __name__ == "__main__":
    main()
