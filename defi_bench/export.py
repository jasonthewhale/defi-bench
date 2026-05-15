"""Build the frontend data export from bench.sqlite + transcripts.

Two entry points:

  build_data(db_path, models_json, transcripts_dir) -> dict
      Pure read of bench.sqlite. Returns the dict served at GET /api/data
      and (when written to disk) frontend/data.json.

  migrate_legacy_data(conn, transcripts_dir) -> dict[str, int]
      Idempotent backfill: ensures epoch_positions exists, fills missing
      position rows from saved transcripts, recomputes total_value_usd
      where it disagrees with the canonical formula. Run once after a
      schema change; safe to re-run.

Helpers below mirror defi_bench.config STABLE/GAS sets so this module can
be used by the API server without pulling in heavy harness deps.
"""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

SYNTH_PALETTE = [
    "#5b8cff", "#d65fc7", "#9c8cff", "#fc7351", "#a855f7",
    "#7d4eff", "#e5b240", "#1f8dff", "#b6509e", "#f472b6",
]

GAS_SYMBOLS = {"ETH", "WETH", "AVAX", "POL", "MATIC", "OKB", "BNB"}
STABLE_SYMBOLS = {
    "USDC", "USDT", "DAI", "USDS", "USDG",
    "FRAX", "PYUSD", "GUSD", "SUSD", "USDE", "SUSDE", "CRVUSD", "LUSD",
}

DUST_USD = 1.0


def _parse_iso(ts: str) -> datetime:
    """Parse Python isoformat or SQLite CURRENT_TIMESTAMP. Naive -> UTC."""
    s = ts.replace("Z", "+00:00")
    d = datetime.fromisoformat(s)
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _humanize_age(first_ts: str | None, now: datetime) -> str:
    if not first_ts:
        return "—"
    try:
        first = _parse_iso(first_ts)
    except ValueError:
        return "—"
    delta = now - first
    if delta.days >= 1:
        return f"{delta.days}d"
    if delta.seconds >= 3600:
        return f"{delta.seconds // 3600}h"
    if delta.seconds >= 60:
        return f"{delta.seconds // 60}m"
    return f"{max(delta.seconds, 0)}s"


def _equity(state: dict) -> float:
    """Recompute equity = liquid stables + DeFi positions. Mirrors state.equity_usd."""
    stables = 0.0
    for chain_toks in (state.get("wallet", {}).get("balances") or {}).values():
        for t in chain_toks:
            if (t.get("symbol") or "").upper() in STABLE_SYMBOLS:
                stables += float(t.get("usd_value") or 0)
    positions = sum(
        float(p.get("currency_amount_usd") or 0)
        for p in (state.get("positions") or [])
    )
    return round(stables + positions, 4)


def _platform_slug(platform: str, chain: str) -> str:
    p = re.sub(r"[^a-z0-9]+", "-", (platform or "unknown").lower()).strip("-")
    c = re.sub(r"[^a-z0-9]+", "-", (chain or "").lower()).strip("-")
    return f"{p}-{c}" if c else p


def _short_label(platform: str) -> str:
    word = (platform or "?").split()[0]
    return word[:4].upper()


def _synth_color(slug: str) -> str:
    h = sum(ord(c) for c in slug)
    return SYNTH_PALETTE[h % len(SYNTH_PALETTE)]


def _read_state_from_transcript(transcripts_dir: Path, model: str, epoch: int) -> dict | None:
    slug = model.replace("/", "_").replace(":", "_")
    path = transcripts_dir / slug / f"epoch_{epoch:03d}.json"
    if not path.exists():
        return None
    try:
        transcript = json.loads(path.read_text())
    except json.JSONDecodeError:
        return None
    user_msg = next(
        (
            m for m in transcript.get("messages", [])
            if m.get("role") == "user"
            and "Current portfolio state" in (m.get("content") or "")
        ),
        None,
    )
    if not user_msg:
        return None
    match = re.search(r"```json\s*([\s\S]*?)```", user_msg["content"])
    if not match:
        return None
    try:
        return json.loads(match.group(1))
    except json.JSONDecodeError:
        return None


def _change_24h(values: list[float], ts_strs: list[str]) -> float:
    """% change vs the value 24h ago. Falls back to the earliest sample if data
    extent is shorter than 24h, so the column is always populated."""
    if len(values) < 2:
        return 0.0
    cur = values[-1]
    cur_t = _parse_iso(ts_strs[-1])
    cutoff = cur_t - timedelta(hours=24)
    prior = values[0]
    for t_str, v in zip(ts_strs, values):
        if _parse_iso(t_str) <= cutoff:
            prior = v
        else:
            break
    return (cur / prior - 1) * 100 if prior else 0.0


def _first_sentence(text: str | None, max_chars: int = 140) -> str:
    if not text:
        return ""
    text = text.strip()
    for sep in (". ", ".\n", "\n"):
        i = text.find(sep)
        if 0 < i <= max_chars:
            return text[: i + 1].strip()
    if len(text) > max_chars:
        return text[: max_chars - 1].rstrip() + "…"
    return text


def _step_text(row: sqlite3.Row) -> str:
    rationale = _first_sentence(row["rationale"])
    if rationale:
        return rationale
    amt = f"{row['amount_human']:.2f}" if row["amount_human"] is not None else "?"
    verb = (row["type"] or "act").title()
    return (
        f"{verb} <b>{amt} {row['from_token'] or '?'}</b> "
        f"on {row['from_chain'] or '?'}."
    )


def _hold_text(rationale: str | None) -> str:
    return _first_sentence(rationale) or "Reviewed portfolio. Action: hold."


def _external_models_cfg(conn: sqlite3.Connection) -> dict[str, dict]:
    """Read external_models, return cfg-shaped entries keyed by 'external/<id>'."""
    try:
        rows = conn.execute(
            "SELECT id, address, name, short, org, color, start_balance "
            "FROM external_models ORDER BY id"
        ).fetchall()
    except sqlite3.OperationalError:
        return {}
    out: dict[str, dict] = {}
    for r in rows:
        out[f"external/{r['id']}"] = {
            "id": r["id"],
            "name": r["name"],
            "short": r["short"] or r["name"][:16],
            "org": r["org"] or "External",
            "color": r["color"] or "#888888",
            "initial": (r["name"][:1] or "?").upper(),
            "paper": False,
            "startBalance": float(r["start_balance"] or 100.0),
            "address": r["address"],
        }
    return out


def _build_positions(
    conn: sqlite3.Connection, cfg: dict, transcripts_dir: Path
) -> dict[str, list[dict]]:
    rows = conn.execute(
        "SELECT p.* FROM epoch_positions p "
        "INNER JOIN ("
        "  SELECT model, wallet, MAX(epoch) AS max_epoch FROM epoch_positions "
        "  GROUP BY model, wallet"
        ") latest ON p.model=latest.model AND p.wallet=latest.wallet "
        "  AND p.epoch=latest.max_epoch "
        "ORDER BY p.currency_amount_usd DESC"
    ).fetchall()

    now = datetime.now(timezone.utc)
    out: dict[str, list[dict]] = {}

    for r in rows:
        edit = cfg.get(r["model"])
        if not edit:
            continue
        size = float(r["currency_amount_usd"])
        if size < DUST_USD:
            continue

        first_invest = conn.execute(
            "SELECT MIN(created_at) FROM step_executions "
            "WHERE model=? AND wallet=? AND type='invest' AND status='executed' "
            "  AND from_chain=?",
            (r["model"], r["wallet"], r["chain"]),
        ).fetchone()

        out.setdefault(edit["id"], []).append(
            {
                "protocol": _platform_slug(r["platform"], r["chain"]),
                "asset": "USDC",
                "size": round(size, 2),
                "apy": 0.0,
                "pnl": 0.0,
                "pnlPct": 0.0,
                "age": _humanize_age(first_invest[0] if first_invest else None, now),
            }
        )
    return out


def _build_protocols_extra(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute(
        "SELECT DISTINCT platform, chain FROM epoch_positions "
        "WHERE currency_amount_usd >= ? ORDER BY platform, chain",
        (DUST_USD,),
    ).fetchall()
    out = []
    for r in rows:
        slug = _platform_slug(r["platform"], r["chain"])
        out.append(
            {
                "id": slug,
                "name": r["platform"],
                "chain": r["chain"],
                "color": _synth_color(slug),
                "category": "DeFi",
                "short": _short_label(r["platform"]),
                "tvl": "—",
                "baseApy": 0.0,
                "url": "",
                "blurb": f"{r['platform']} position on {r['chain']}.",
            }
        )
    return out


def migrate_legacy_data(conn: sqlite3.Connection, transcripts_dir: Path) -> dict[str, int]:
    """Idempotent backfills. Run once after schema changes. Safe to re-run.

    Returns counts of changed rows so callers can log."""
    conn.executescript(
        "CREATE TABLE IF NOT EXISTS epoch_positions ("
        "  model TEXT NOT NULL, wallet TEXT NOT NULL, epoch INTEGER NOT NULL, "
        "  ts TEXT NOT NULL, platform TEXT NOT NULL, platform_id TEXT, "
        "  chain TEXT NOT NULL, currency_amount_usd REAL NOT NULL, "
        "  investment_count INTEGER, "
        "  PRIMARY KEY (model, wallet, epoch, platform, chain));"
    )

    backfilled = 0
    if transcripts_dir.exists():
        rows = conn.execute(
            "SELECT m.model, m.wallet, m.epoch, m.ts FROM epoch_metrics m "
            "LEFT JOIN epoch_positions p "
            "  ON p.model=m.model AND p.wallet=m.wallet AND p.epoch=m.epoch "
            "WHERE p.epoch IS NULL"
        ).fetchall()
        for r in rows:
            state = _read_state_from_transcript(transcripts_dir, r["model"], r["epoch"])
            if not state:
                continue
            positions = state.get("positions") or []
            with conn:
                for p in positions:
                    conn.execute(
                        "INSERT OR REPLACE INTO epoch_positions(model, wallet, epoch, ts, "
                        "platform, platform_id, chain, currency_amount_usd, investment_count) "
                        "VALUES(?,?,?,?,?,?,?,?,?)",
                        (
                            r["model"], r["wallet"], r["epoch"], r["ts"],
                            p.get("platform") or "",
                            str(p.get("platform_id") or ""),
                            p.get("chain") or "",
                            float(p.get("currency_amount_usd") or 0),
                            p.get("investment_count"),
                        ),
                    )
            backfilled += 1

    repriced = 0
    rows = conn.execute(
        "SELECT model, wallet, epoch, total_value_usd FROM epoch_metrics"
    ).fetchall()
    for r in rows:
        state = _read_state_from_transcript(transcripts_dir, r["model"], r["epoch"])
        if not state:
            continue
        correct = _equity(state)
        if abs(correct - r["total_value_usd"]) < 0.01:
            continue
        with conn:
            conn.execute(
                "UPDATE epoch_metrics SET total_value_usd=?, "
                "  yield_since_start_usd=? - 100.0 "
                "WHERE model=? AND wallet=? AND epoch=?",
                (correct, correct, r["model"], r["wallet"], r["epoch"]),
            )
        repriced += 1

    return {"backfilled_positions": backfilled, "repriced_metrics": repriced}


def build_data(db_path: Path, models_json: Path, transcripts_dir: Path) -> dict:
    """Read-only. Build the dict consumed by the frontend (and written to data.json)."""
    if not db_path.exists():
        raise FileNotFoundError(f"db not found: {db_path}")

    cfg = json.loads(models_json.read_text())
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        cfg.update(_external_models_cfg(conn))

        wallet_by_model: dict[str, str] = {
            r["model"]: r["wallet"]
            for r in conn.execute(
                "SELECT model, wallet FROM epoch_metrics GROUP BY model"
            ).fetchall()
        }

        metric_rows = conn.execute(
            "SELECT model, epoch, ts, total_value_usd, tool_calls_used, action, "
            "cost_input_tokens, cost_output_tokens "
            "FROM epoch_metrics ORDER BY model, epoch"
        ).fetchall()

        tx_count_by_model: dict[str, int] = {
            r["model"]: r["cnt"]
            for r in conn.execute(
                "SELECT model, COUNT(*) AS cnt FROM step_executions "
                "WHERE status='executed' GROUP BY model"
            ).fetchall()
        }

        series: dict[str, list[float]] = {}
        ts_map: dict[str, list[str]] = {}
        tokens_by_epoch: dict[tuple[str, int], int] = {}
        total_tokens_by_model: dict[str, int] = {}

        for r in metric_rows:
            edit = cfg.get(r["model"])
            if not edit:
                continue
            m_id = edit["id"]
            series.setdefault(m_id, []).append(r["total_value_usd"])
            ts_map.setdefault(m_id, []).append(r["ts"])
            tokens_by_epoch[(r["model"], r["epoch"])] = r["cost_output_tokens"] or 0
            total_tokens_by_model[m_id] = (
                total_tokens_by_model.get(m_id, 0)
                + (r["cost_input_tokens"] or 0)
                + (r["cost_output_tokens"] or 0)
            )

        models_out: list[dict] = []
        summary_out: list[dict] = []
        for litellm_id, edit in cfg.items():
            m_id = edit["id"]
            if m_id not in series:
                continue
            s = series[m_id]
            cur = s[-1]
            start = float(edit["startBalance"])
            address = edit.get("address") or wallet_by_model.get(litellm_id, "")
            models_out.append({**edit, "address": address})
            summary_out.append(
                {
                    **edit,
                    "address": address,
                    "current": cur,
                    "pnl": cur - start,
                    "pnlPct": (cur / start - 1) * 100 if start else 0.0,
                    "change24h": _change_24h(s, ts_map[m_id]),
                    "series": s,
                    "ts": ts_map[m_id],
                    "totalTokens": total_tokens_by_model.get(m_id) or None,
                    "txCount": tx_count_by_model.get(litellm_id, 0),
                }
            )
        summary_out.sort(key=lambda x: -x["current"])

        all_ts = [_parse_iso(t) for arr in ts_map.values() for t in arr]
        extent_ms = (
            int((max(all_ts) - min(all_ts)).total_seconds() * 1000)
            if len(all_ts) >= 2
            else 0
        )

        decision_rows = conn.execute(
            "SELECT model, epoch, ts, rationale, decision_json "
            "FROM epoch_decisions ORDER BY epoch DESC"
        ).fetchall()

        reasoning: dict[str, list[dict]] = {}
        activity: list[dict] = []

        for r in decision_rows:
            edit = cfg.get(r["model"])
            if not edit:
                continue
            m_id = edit["id"]
            if m_id not in series:
                continue
            decision = json.loads(r["decision_json"]) if r["decision_json"] else {}
            first_step = (decision.get("steps") or [{}])[0] if decision else {}
            reasoning.setdefault(m_id, []).append(
                {
                    "time": r["ts"],
                    "text": r["rationale"] or "",
                    "cmd": first_step.get("tx_hash"),
                }
            )
            if (decision.get("action") or "") == "hold":
                activity.append(
                    {
                        "id": f"think-{m_id}-{r['epoch']}",
                        "modelId": m_id,
                        "kind": "think",
                        "time": r["ts"],
                        "text": _hold_text(r["rationale"]),
                        "tokensUsed": tokens_by_epoch.get((r["model"], r["epoch"]), 0),
                    }
                )

        step_rows = conn.execute(
            "SELECT id, model, epoch, type, investment_id, from_token, to_token, "
            "from_chain, to_chain, amount_human, status, tx_hash, rationale, created_at "
            "FROM step_executions ORDER BY id DESC LIMIT 200"
        ).fetchall()

        for r in step_rows:
            edit = cfg.get(r["model"])
            if not edit:
                continue
            m_id = edit["id"]
            if m_id not in series:
                continue
            kind = "stake" if r["type"] in ("invest", "withdraw") else "trade"
            activity.append(
                {
                    "id": f"step-{r['id']}",
                    "modelId": m_id,
                    "kind": kind,
                    "time": r["created_at"],
                    "text": _step_text(r),
                    "tokensUsed": tokens_by_epoch.get((r["model"], r["epoch"]), 0),
                }
            )

        activity.sort(key=lambda a: a["time"], reverse=True)
        activity = activity[:9]

        positions = _build_positions(conn, cfg, transcripts_dir)
        protocols_extra = _build_protocols_extra(conn)

        return {
            "MODELS": models_out,
            "SERIES": series,
            "TS": ts_map,
            "SUMMARY": summary_out,
            "REASONING": reasoning,
            "ACTIVITY": activity,
            "POSITIONS": positions,
            "PROTOCOLS_EXTRA": protocols_extra,
            "DATA_EXTENT_MS": extent_ms,
            "GENERATED_AT": datetime.now(timezone.utc).isoformat(),
        }
    finally:
        conn.close()
