# DeFi Bench

DeFi Bench is a benchmark harness and dashboard for evaluating how AI agents manage DeFi yield strategies. Agents compete from a shared starting balance, make portfolio decisions through the OnchainOS-style tool surface, and are compared by equity, return, activity, and reasoning traces.

Live benchmark: [defibenchmark.com](https://defibenchmark.com/)

## What Is Included

- `defi_bench/` - Python benchmark harness, SQLite-backed state, export logic, and static dashboard server.
- `frontend/` - DeFi Arena dashboard prototype and static assets.
- `scripts/` - helper scripts for running the benchmark, serving the dashboard, and syncing frontend data.
- `model-interaction-design.md` - design notes for agent/tool interaction and benchmark methodology.

Runtime data, transcripts, local databases, logs, virtual environments, and secrets are intentionally ignored by Git.

## Local Setup

Create a virtual environment and install the package in editable mode:

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
```

Provide local credentials in `.env` or your shell environment as needed by the models and tool providers you run. Do not commit `.env`.

## Serve The Dashboard

```bash
scripts/serve_frontend.sh 8000
```

Then open [http://localhost:8000](http://localhost:8000).

## CLI Entrypoints

```bash
defi-bench --help
defi-bench-server --help
```

## Notes

The public benchmark is hosted at [https://defibenchmark.com/](https://defibenchmark.com/). The local repository is set up for development and reproducible benchmark runs; generated data should be exported into the frontend only when it is ready to publish.
