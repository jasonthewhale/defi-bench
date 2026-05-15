"""Command-line entry point."""
from __future__ import annotations

import argparse
import gzip
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .config import MODELS, account_id_for, wallet_for
from .db import DB
from .harness import run_epoch
from .mcp_client import MCPClient
from .state import epoch_zero_state, live_state, query_equity

DUMMY_WALLET = "0x000000000000000000000000000000000000dEaD"
DEFAULT_TRANSCRIPT_DIR = Path("transcripts")


def _slug(model: str) -> str:
    return model.replace("/", "_").replace(":", "_")


def _sleep_until_next_boundary(period_secs: int) -> None:
    """Sleep until the next wall-clock multiple of period_secs (UTC epoch).
    With period_secs=3600 this lands every round on the top of the hour."""
    now = time.time()
    next_t = ((int(now) // period_secs) + 1) * period_secs
    delay = max(1.0, next_t - now)
    print(f"  sleeping {delay:.0f}s until next boundary...", file=sys.stderr)
    time.sleep(delay)


def _render_markdown(model: str, wallet: str, epoch: int, result_dict: dict, messages: list[dict]) -> str:
    lines = [
        f"# {model} — epoch {epoch}",
        f"- wallet: `{wallet}`",
        f"- tool calls used: {result_dict.get('tool_calls_used')}",
        f"- cost: {json.dumps(result_dict.get('cost') or {})}",
        f"- decision: ```json\n{json.dumps(result_dict.get('decision'), indent=2)}\n```",
        "",
        "---",
    ]
    for i, m in enumerate(messages):
        role = m.get("role", "?")
        lines.append(f"\n## [{i}] {role}")
        if role == "tool":
            lines.append(f"`tool_call_id={m.get('tool_call_id')}`")
            lines.append("```\n" + str(m.get("content", ""))[:6000] + "\n```")
            continue
        content = m.get("content") or ""
        if content:
            lines.append(content if isinstance(content, str) else json.dumps(content, indent=2))
        for tc in m.get("tool_calls", []) or []:
            fn = tc.get("function", {})
            lines.append(f"\n**tool_call** `{fn.get('name')}` (id={tc.get('id')})")
            lines.append("```json\n" + str(fn.get("arguments", "")) + "\n```")
    return "\n".join(lines)


def _save_transcript(out_dir: Path, model: str, epoch: int, payload: dict, messages: list[dict]) -> Path:
    sub = out_dir / _slug(model)
    sub.mkdir(parents=True, exist_ok=True)
    json_path = sub / f"epoch_{epoch:03d}.json"
    md_path = sub / f"epoch_{epoch:03d}.md"
    json_path.write_text(json.dumps({**payload, "messages": messages}, indent=2, default=str))
    md_path.write_text(_render_markdown(model, payload["wallet"], epoch, payload, messages))
    return json_path


def _load_env_file(path: Path) -> None:
    """Minimal .env loader — KEY=VALUE per line, # comments, optional quotes.
    Existing env vars take precedence (won't be overwritten)."""
    if not path.exists():
        return
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _bootstrap_env() -> None:
    """Look for .env in cwd, then in the project root (two levels up)."""
    for candidate in (Path.cwd() / ".env", Path(__file__).resolve().parent.parent / ".env"):
        _load_env_file(candidate)


def _switch_account(account_id: str) -> None:
    """Switch the active onchainos account. Raises on non-zero exit.
    Must be called BEFORE spawning the MCP subprocess so the new account is picked up."""
    result = subprocess.run(
        ["onchainos", "wallet", "switch", account_id],
        capture_output=True, text=True, timeout=30,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"onchainos wallet switch {account_id} failed: "
            f"{(result.stderr or result.stdout).strip()}"
        )


def _check_anthropic_env() -> None:
    has_key = os.environ.get("CLAUDE_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")
    if not has_key:
        print(
            "No Anthropic credentials found. Set CLAUDE_API_KEY (and optionally CLAUDE_BASE_URL) "
            "in .env or your shell.",
            file=sys.stderr,
        )
        sys.exit(2)


def _run_one(
    model: str,
    wallet: str,
    state: dict,
    mcp: MCPClient,
    db: DB | None,
    transcript_dir: Path | None,
) -> dict:
    try:
        result = run_epoch(
            model=model,
            wallet_address=wallet,
            state=state,
            mcp=mcp,
        )
    except Exception as e:
        return {"model": model, "error": f"{type(e).__name__}: {e}"}

    decision = result.decision or {}
    if db:
        db.write_positions(
            model=model,
            wallet=wallet,
            epoch=state["epoch"],
            ts=state["timestamp"],
            positions=state.get("positions") or [],
        )
        db.write_epoch(
            model=model,
            wallet=wallet,
            epoch=state["epoch"],
            ts=state["timestamp"],
            total_value_usd=state["total_value_usd"],
            yield_since_start_usd=state["stats"].get("yield_usd", 0.0),
            gas_spent_usd=state["stats"].get("gas_spent_usd", 0.0),
            tool_calls_used=result.tool_calls_used,
            action=decision.get("action"),
            cost_input_tokens=result.cost.get("input_tokens"),
            cost_output_tokens=result.cost.get("output_tokens"),
            rationale=decision.get("rationale"),
            decision=result.decision,
            steps=decision.get("steps") or [],
        )

    payload = {
        "model": model,
        "wallet": wallet,
        "epoch": state["epoch"],
        "tool_calls_used": result.tool_calls_used,
        "cost": result.cost,
        "decision": result.decision,
        "tool_log": [
            {"seq": e["seq"], "name": e["name"], "error": e["error"]}
            for e in result.tool_log
        ],
        "raw_text": (result.raw_text or "")[:2000],
    }

    if transcript_dir is not None:
        path = _save_transcript(transcript_dir, model, state["epoch"], payload, result.messages)
        payload["transcript"] = str(path)

    return payload


def cmd_retention(args: argparse.Namespace) -> None:
    """Compress old transcripts and delete very old ones."""
    root = Path(args.transcripts)
    if not root.exists():
        print(f"transcripts dir not found: {root}", file=sys.stderr)
        return

    now = time.time()
    gzip_cutoff = now - args.gzip_after_days * 86400
    delete_cutoff = now - args.delete_after_days * 86400
    gzipped = deleted = 0

    for path in root.rglob("*"):
        if not path.is_file():
            continue
        mtime = path.stat().st_mtime
        if mtime < delete_cutoff:
            path.unlink()
            deleted += 1
            continue
        if path.suffix == ".gz":
            continue
        if mtime < gzip_cutoff:
            gz_path = path.with_suffix(path.suffix + ".gz")
            with path.open("rb") as src, gzip.open(gz_path, "wb") as dst:
                shutil.copyfileobj(src, dst)
            path.unlink()
            gzipped += 1

    print(f"retention: gzipped={gzipped} deleted={deleted}")


def _next_epoch(db: DB, model: str, wallet: str) -> int:
    cur = db.conn.execute(
        "SELECT COALESCE(MAX(epoch)+1, 0) FROM epoch_metrics WHERE model=? AND wallet=?",
        (model, wallet),
    )
    return int(cur.fetchone()[0])


def cmd_run(args: argparse.Namespace) -> None:
    _bootstrap_env()
    _check_anthropic_env()

    model = args.model
    if args.wallet:
        wallet = args.wallet
    else:
        try:
            wallet = wallet_for(model)
        except KeyError as e:
            print(f"{e}. Pass --wallet explicitly or set MODEL_WALLETS in .env.", file=sys.stderr)
            sys.exit(2)

    try:
        account_id = account_id_for(model)
    except KeyError as e:
        print(f"{e}", file=sys.stderr)
        sys.exit(2)
    print(f"--- switching onchainos account -> {account_id} ---", file=sys.stderr)
    _switch_account(account_id)

    db = DB(args.db)
    transcript_dir = Path(args.transcripts) if args.transcripts else None
    continuous = getattr(args, "continuous", False)
    rounds_label = "continuous" if continuous else str(args.rounds)

    print(f"--- live run: model={model} wallet={wallet} rounds={rounds_label} interval={args.interval_secs}s ---", file=sys.stderr)

    i = 0
    with MCPClient() as mcp:
        while True:
            epoch_n = _next_epoch(db, model, wallet)
            round_label = f"{i+1}" if continuous else f"{i+1}/{args.rounds}"
            print(f"\n[round {round_label}] epoch={epoch_n} building live state...", file=sys.stderr)
            state = live_state(
                wallet_address=wallet, mcp=mcp, db=db, model=model, epoch_n=epoch_n,
            )
            print(
                f"  total_value=${state['total_value_usd']} "
                f"yield=${state['stats']['yield_usd']} "
                f"positions={len(state['positions'])} "
                f"history={len(state['recent_history'])}",
                file=sys.stderr,
            )
            payload = _run_one(model, wallet, state, mcp, db, transcript_dir)
            decision = payload.get("decision") or {}
            print(
                f"  -> action={decision.get('action')} "
                f"steps={len(decision.get('steps') or [])} "
                f"tool_calls={payload.get('tool_calls_used')} "
                f"cost={payload.get('cost')}",
                file=sys.stderr,
            )
            if payload.get("error"):
                print(f"  ERROR: {payload['error']}", file=sys.stderr)
            i += 1
            if not continuous and i >= args.rounds:
                break
            _sleep_until_next_boundary(args.interval_secs)

    print("\n--- run complete ---", file=sys.stderr)


def cmd_run_all(args: argparse.Namespace) -> None:
    """Run every configured model in sequence for each round.
    For each round: for each model -> switch onchainos account -> spawn fresh MCPClient -> run one epoch.
    Then sleep --interval-secs before the next round.
    Pass --continuous to loop forever; pass --include-external to also sample external models each round."""
    _bootstrap_env()
    _check_anthropic_env()

    models = args.models or MODELS
    db = DB(args.db)
    transcript_dir = Path(args.transcripts) if args.transcripts else None
    continuous = getattr(args, "continuous", False)
    include_external = getattr(args, "include_external", False)
    rounds_label = "continuous" if continuous else str(args.rounds)

    print(
        f"--- live run-all: models={len(models)} rounds={rounds_label} "
        f"interval={args.interval_secs}s"
        f"{' +external' if include_external else ''} ---",
        file=sys.stderr,
    )

    round_idx = 0
    while True:
        round_label = f"{round_idx + 1}" if continuous else f"{round_idx + 1}/{args.rounds}"
        print(f"\n=== round {round_label} ===", file=sys.stderr)
        for model in models:
            try:
                wallet = wallet_for(model)
                account_id = account_id_for(model)
            except KeyError as e:
                print(f"  SKIP {model}: {e}", file=sys.stderr)
                continue

            print(f"\n[{model}] switching account -> {account_id}", file=sys.stderr)
            try:
                _switch_account(account_id)
            except RuntimeError as e:
                print(f"  switch failed: {e}", file=sys.stderr)
                continue

            with MCPClient() as mcp:
                epoch_n = _next_epoch(db, model, wallet)
                print(f"[{model}] epoch={epoch_n} building live state...", file=sys.stderr)
                try:
                    state = live_state(
                        wallet_address=wallet, mcp=mcp, db=db, model=model, epoch_n=epoch_n,
                    )
                except Exception as exc:
                    print(f"  SKIP {model}: live_state failed: {type(exc).__name__}: {exc}", file=sys.stderr)
                    continue
                print(
                    f"  total_value=${state['total_value_usd']} "
                    f"yield=${state['stats']['yield_usd']} "
                    f"positions={len(state['positions'])} "
                    f"history={len(state['recent_history'])}",
                    file=sys.stderr,
                )
                payload = _run_one(model, wallet, state, mcp, db, transcript_dir)
                decision = payload.get("decision") or {}
                print(
                    f"  -> action={decision.get('action')} "
                    f"steps={len(decision.get('steps') or [])} "
                    f"tool_calls={payload.get('tool_calls_used')} "
                    f"cost={payload.get('cost')}",
                    file=sys.stderr,
                )
                if payload.get("error"):
                    print(f"  ERROR: {payload['error']}", file=sys.stderr)

        if include_external:
            _sample_external_once(db)

        round_idx += 1
        if not continuous and round_idx >= args.rounds:
            break

        print("\n--- round complete ---", file=sys.stderr)
        _sleep_until_next_boundary(args.interval_secs)

    print("\n--- run-all complete ---", file=sys.stderr)


def _sample_external_once(db: DB) -> None:
    from datetime import datetime, timezone

    entrants = db.list_external_models()
    if not entrants:
        print("no external models registered", file=sys.stderr)
        return

    print(f"--- sampling {len(entrants)} external model(s) ---", file=sys.stderr)
    with MCPClient() as mcp:
        for e in entrants:
            model = f"external/{e['id']}"
            wallet = e["address"]
            try:
                equity, _balances, positions = query_equity(wallet_address=wallet, mcp=mcp)
            except Exception as exc:
                print(f"  {model}: ERROR {type(exc).__name__}: {exc}", file=sys.stderr)
                continue
            epoch_n = _next_epoch(db, model, wallet)
            ts = datetime.now(timezone.utc).isoformat()
            start = float(e.get("start_balance") or 100.0)
            db.write_epoch(
                model=model, wallet=wallet, epoch=epoch_n, ts=ts,
                total_value_usd=equity,
                yield_since_start_usd=round(equity - start, 4),
                gas_spent_usd=0.0,
                tool_calls_used=0,
                action=None,
                rationale=None,
                decision=None,
                steps=(),
            )
            db.write_positions(
                model=model, wallet=wallet, epoch=epoch_n, ts=ts,
                positions=positions,
            )
            print(f"  {model} epoch={epoch_n} equity=${equity} positions={len(positions)}", file=sys.stderr)


def cmd_sample_external(args: argparse.Namespace) -> None:
    """Poll equity for every registered external model and write one epoch_metrics row each.

    Read-only: no account switch (queries take address as a param), no transcripts,
    no decisions. Pass --loop to keep sampling forever at --interval-secs cadence —
    same screen pattern as the bench `run-all`.
    """
    db = DB(args.db)
    while True:
        _sample_external_once(db)
        if not args.loop:
            return
        _sleep_until_next_boundary(args.interval_secs)


def cmd_dryrun(args: argparse.Namespace) -> None:
    _bootstrap_env()
    _check_anthropic_env()

    models = [args.model] if args.model else MODELS
    wallet = args.wallet or DUMMY_WALLET
    state = epoch_zero_state(wallet)
    db = DB(args.db) if args.db else None
    transcript_dir = Path(args.transcripts) if args.transcripts else None

    results: list[dict] = []
    with MCPClient() as mcp:
        for model in models:
            print(f"--- {model} ---", file=sys.stderr)
            results.append(_run_one(model, wallet, state, mcp, db, transcript_dir))

    print(json.dumps({"wallet": wallet, "results": results}, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(prog="defi-bench")
    sub = parser.add_subparsers(dest="cmd", required=True)

    dr = sub.add_parser("dryrun", help="Run one epoch without executing transactions")
    dr.add_argument("--model", help="Single model id; if omitted, runs all in config.MODELS")
    dr.add_argument("--wallet", help="Wallet address (defaults to a placeholder for dry-run)")
    dr.add_argument("--db", default="data/bench.sqlite", help="SQLite path; pass empty string to disable")
    dr.add_argument(
        "--transcripts",
        default=str(DEFAULT_TRANSCRIPT_DIR),
        help="Directory to write per-(model,epoch) chat transcripts. Pass empty string to disable.",
    )
    dr.set_defaults(func=cmd_dryrun)

    lr = sub.add_parser("run", help="Multi-round live run against a real wallet")
    lr.add_argument("--model", required=True, help="Model id (e.g. anthropic/claude-opus-4-7)")
    lr.add_argument("--wallet", help="Override the wallet address. Defaults to config.MODEL_WALLETS[model].")
    lr.add_argument("--rounds", type=int, default=3)
    lr.add_argument("--continuous", action="store_true", help="Loop forever, ignoring --rounds")
    lr.add_argument("--interval-secs", type=int, default=300)
    lr.add_argument("--db", default="data/bench.sqlite")
    lr.add_argument("--transcripts", default=str(DEFAULT_TRANSCRIPT_DIR))
    lr.set_defaults(func=cmd_run)

    ra = sub.add_parser("run-all", help="Run all models in sequence for each round")
    ra.add_argument("--models", nargs="+", help="Override model list (default: config.MODELS)")
    ra.add_argument("--rounds", type=int, default=3)
    ra.add_argument("--continuous", action="store_true", help="Loop forever, ignoring --rounds")
    ra.add_argument(
        "--include-external", action="store_true",
        help="Also sample equity for registered external models at the end of each round",
    )
    ra.add_argument(
        "--interval-secs", type=int, default=3600,
        help="Seconds between rounds (default 3600 = 60min)",
    )
    ra.add_argument("--db", default="data/bench.sqlite")
    ra.add_argument("--transcripts", default=str(DEFAULT_TRANSCRIPT_DIR))
    ra.set_defaults(func=cmd_run_all)

    se = sub.add_parser(
        "sample-external",
        help="Sample equity for all registered external models (one epoch_metrics row each).",
    )
    se.add_argument("--db", default="data/bench.sqlite")
    se.add_argument(
        "--loop", action="store_true",
        help="Keep sampling forever at --interval-secs cadence (run inside screen).",
    )
    se.add_argument(
        "--interval-secs", type=int, default=3600,
        help="Seconds between samples when --loop (default 3600 = 60min)",
    )
    se.set_defaults(func=cmd_sample_external)

    rt = sub.add_parser("retention", help="Gzip old transcripts and delete very old ones")
    rt.add_argument("--transcripts", default=str(DEFAULT_TRANSCRIPT_DIR))
    rt.add_argument("--gzip-after-days", type=int, default=7)
    rt.add_argument("--delete-after-days", type=int, default=30)
    rt.set_defaults(func=cmd_retention)

    args = parser.parse_args()
    if hasattr(args, "db"):
        args.db = args.db or None
    if hasattr(args, "transcripts"):
        args.transcripts = args.transcripts or None
    args.func(args)


if __name__ == "__main__":
    main()
