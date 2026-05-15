"""Unified HTTP server: static frontend + JSON API + register endpoint.

Routes:
    GET  /                  → frontend/DeFi Arena.html
    GET  /<path>            → frontend/<path>  (assets, src/*.jsx, logos/*)
    GET  /api/health        → {"ok": true}
    GET  /api/data          → live JSON export from bench.sqlite + transcripts
    POST /api/register      → register an external model (validates funding)
    POST /register          → alias of /api/register (backwards compat)

Run on the Lightsail box where onchainos is authenticated:

    python -m defi_bench.server --port 8080 \\
        --db data/bench.sqlite --frontend-dir frontend \\
        --models-json frontend/models.json --transcripts transcripts

Threaded so a slow MCP-backed register call doesn't block static asset
fetches from the dashboard.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import traceback
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .db import DB
from .export import build_data, _synth_color
from .mcp_client import MCPClient
from .state import query_equity

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
ADDR_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")

PRINCIPAL_MIN = 99.0
PRINCIPAL_MAX = 101.0

DEFAULT_INDEX = "DeFi Arena.html"


def _validate_register(body: dict) -> tuple[dict | None, str | None]:
    if not isinstance(body, dict):
        return None, "body must be a JSON object"

    mid = (body.get("id") or "").strip()
    if not ID_RE.match(mid):
        return None, "id must match ^[a-z0-9][a-z0-9-]{0,63}$"

    addr = (body.get("address") or "").strip()
    if not ADDR_RE.match(addr):
        return None, "address must be a 0x-prefixed 40-hex EVM address"

    name = (body.get("name") or "").strip()
    if not (1 <= len(name) <= 80):
        return None, "name must be 1..80 chars"

    short = (body.get("short") or "").strip() or None
    if short and len(short) > 24:
        return None, "short must be <= 24 chars"

    org = (body.get("org") or "").strip() or None
    if org and len(org) > 40:
        return None, "org must be <= 40 chars"

    color = (body.get("color") or "").strip() or None
    if color and not COLOR_RE.match(color):
        return None, "color must be a #RRGGBB hex string"
    if not color:
        color = _synth_color(mid)

    return {
        "id": mid,
        "address": addr,
        "name": name,
        "short": short,
        "org": org,
        "color": color,
    }, None


class _Handler(SimpleHTTPRequestHandler):
    server_version = "DefiBench/1.0"

    # Populated on the per-server subclass by _make_server.
    db: DB
    db_path: Path
    models_json: Path
    transcripts_dir: Path
    frontend_dir: Path

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(self.frontend_dir), **kwargs)

    def log_message(self, fmt, *args):
        sys.stderr.write(f"[bench] {self.address_string()} - {fmt % args}\n")

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    # ---- GET ----
    def do_GET(self):
        route = self.path.split("?", 1)[0]
        if route == "/api/health":
            return self._send_json(200, {"ok": True})
        if route == "/api/data":
            try:
                data = build_data(self.db_path, self.models_json, self.transcripts_dir)
            except FileNotFoundError as e:
                return self._send_json(503, {"ok": False, "error": str(e)})
            except Exception as e:
                sys.stderr.write(f"[bench] /api/data error: {type(e).__name__}: {e}\n")
                traceback.print_exc(file=sys.stderr)
                return self._send_json(500, {"ok": False, "error": "failed to build data"})
            return self._send_json(200, data)

        if route == "/":
            self.path = "/" + DEFAULT_INDEX
        return super().do_GET()

    # ---- POST ----
    def do_POST(self):
        route = self.path.split("?", 1)[0]
        if route not in ("/api/register", "/register"):
            return self._send_json(404, {"ok": False, "error": "not found"})

        length = int(self.headers.get("Content-Length") or 0)
        try:
            raw = self.rfile.read(length).decode("utf-8") if length else ""
            body = json.loads(raw) if raw else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            return self._send_json(400, {"ok": False, "error": "body must be valid JSON"})

        payload, err = _validate_register(body)
        if err:
            return self._send_json(400, {"ok": False, "error": err})
        assert payload

        try:
            with MCPClient() as mcp:
                equity, _balances, _positions = query_equity(
                    wallet_address=payload["address"], mcp=mcp,
                )
        except Exception as e:
            sys.stderr.write(f"[bench] mcp error: {type(e).__name__}: {e}\n")
            traceback.print_exc(file=sys.stderr)
            return self._send_json(502, {"ok": False, "error": "failed to query onchainos"})

        if not (PRINCIPAL_MIN <= equity <= PRINCIPAL_MAX):
            return self._send_json(
                422,
                {
                    "ok": False,
                    "error": f"equity ${equity} not in [${PRINCIPAL_MIN}, ${PRINCIPAL_MAX}]",
                    "equity_usd": equity,
                },
            )

        self.db.upsert_external_model(
            id=payload["id"],
            address=payload["address"],
            name=payload["name"],
            short=payload["short"],
            org=payload["org"],
            color=payload["color"],
        )
        return self._send_json(200, {"ok": True, "model": payload, "equity_usd": equity})


def _make_server(
    host: str,
    port: int,
    db_path: Path,
    models_json: Path,
    transcripts_dir: Path,
    frontend_dir: Path,
) -> ThreadingHTTPServer:
    db = DB(str(db_path))

    class Handler(_Handler):
        pass

    Handler.db = db
    Handler.db_path = db_path
    Handler.models_json = models_json
    Handler.transcripts_dir = transcripts_dir
    Handler.frontend_dir = frontend_dir
    return ThreadingHTTPServer((host, port), Handler)


def main() -> None:
    p = argparse.ArgumentParser(prog="defi-bench-server")
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--db", default="data/bench.sqlite")
    p.add_argument("--frontend-dir", default="frontend")
    p.add_argument("--models-json", default="frontend/models.json")
    p.add_argument("--transcripts", default="transcripts")
    args = p.parse_args()

    server = _make_server(
        args.host,
        args.port,
        Path(args.db),
        Path(args.models_json),
        Path(args.transcripts),
        Path(args.frontend_dir),
    )
    print(
        f"defi-bench server listening on http://{args.host}:{args.port} "
        f"(frontend={args.frontend_dir}, db={args.db})",
        file=sys.stderr,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("shutting down", file=sys.stderr)
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
