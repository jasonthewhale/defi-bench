#!/usr/bin/env python3
"""Live multi-model bench runner.

Each round runs every configured model in sequence: switch onchainos account,
spawn a fresh MCP subprocess, run one epoch, tear down. Sleep between rounds.
Defaults: 3 rounds, 60min between rounds.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Allow running this file directly from anywhere: `python scripts/run.py`.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from defi_bench.cli import DEFAULT_TRANSCRIPT_DIR, cmd_run_all


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--continuous", action="store_true", help="Loop forever, ignoring --rounds")
    parser.add_argument(
        "--include-external", action="store_true",
        help="Also sample equity for registered external models each round",
    )
    parser.add_argument(
        "--interval-secs", type=int, default=3600,
        help="Seconds between rounds (default 3600 = 60min)",
    )
    parser.add_argument(
        "--models", nargs="+",
        help="Override model list (default: config.MODELS)",
    )
    parser.add_argument("--db", default="data/bench.sqlite")
    parser.add_argument("--transcripts", default=str(DEFAULT_TRANSCRIPT_DIR))
    args = parser.parse_args()

    args.db = args.db or None
    args.transcripts = args.transcripts or None

    cmd_run_all(args)


if __name__ == "__main__":
    main()
