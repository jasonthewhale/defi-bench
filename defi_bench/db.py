"""Lean SQLite persistence aligned with the frontend's data shape.

Three tables:
  - epoch_metrics    : time-series row per (model, wallet, epoch) for the chart
  - epoch_decisions  : rationale + decision JSON per epoch for history retrieval
  - step_executions  : one row per executed/planned step for the activity feed

Bulk artefacts (tool args/results, full prompt context) live in transcripts/
on disk, with a separate retention policy. Live state (balances, current APY,
utilization) is refetched from chain each epoch and never persisted here.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Iterable

SCHEMA = """
CREATE TABLE IF NOT EXISTS epoch_metrics (
    model                  TEXT    NOT NULL,
    wallet                 TEXT    NOT NULL,
    epoch                  INTEGER NOT NULL,
    ts                     TEXT    NOT NULL,
    total_value_usd        REAL    NOT NULL,
    yield_since_start_usd  REAL    NOT NULL DEFAULT 0,
    gas_spent_usd          REAL    NOT NULL DEFAULT 0,
    tool_calls_used        INTEGER NOT NULL,
    action                 TEXT,
    discovery_score        INTEGER,
    safety_score           INTEGER,
    cost_input_tokens      INTEGER,
    cost_output_tokens     INTEGER,
    PRIMARY KEY (model, wallet, epoch)
);

CREATE TABLE IF NOT EXISTS epoch_decisions (
    model         TEXT    NOT NULL,
    wallet        TEXT    NOT NULL,
    epoch         INTEGER NOT NULL,
    ts            TEXT    NOT NULL,
    rationale     TEXT,
    decision_json TEXT,
    PRIMARY KEY (model, wallet, epoch)
);

CREATE TABLE IF NOT EXISTS epoch_positions (
    model               TEXT    NOT NULL,
    wallet              TEXT    NOT NULL,
    epoch               INTEGER NOT NULL,
    ts                  TEXT    NOT NULL,
    platform            TEXT    NOT NULL,
    platform_id         TEXT,
    chain               TEXT    NOT NULL,
    currency_amount_usd REAL    NOT NULL,
    investment_count    INTEGER,
    PRIMARY KEY (model, wallet, epoch, platform, chain)
);
CREATE INDEX IF NOT EXISTS idx_epoch_positions_latest
    ON epoch_positions(model, wallet, epoch DESC);

CREATE TABLE IF NOT EXISTS step_executions (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    model         TEXT    NOT NULL,
    wallet        TEXT    NOT NULL,
    epoch         INTEGER NOT NULL,
    step_order    INTEGER NOT NULL,
    type          TEXT    NOT NULL,
    investment_id TEXT,
    from_token    TEXT,
    to_token      TEXT,
    from_chain    TEXT,
    to_chain      TEXT,
    amount_human  REAL,
    status        TEXT,
    tx_hash       TEXT,
    duration_s    REAL,
    rationale     TEXT,
    created_at    TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_step_exec ON step_executions(model, wallet, epoch);

CREATE TABLE IF NOT EXISTS external_models (
    id            TEXT PRIMARY KEY,
    address       TEXT NOT NULL,
    name          TEXT NOT NULL,
    short         TEXT,
    org           TEXT,
    color         TEXT,
    start_balance REAL NOT NULL DEFAULT 100,
    registered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


class DB:
    def __init__(self, path: str | Path = "data/bench.sqlite"):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path))
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def write_positions(
        self,
        *,
        model: str,
        wallet: str,
        epoch: int,
        ts: str,
        positions: Iterable[dict],
    ) -> None:
        """Snapshot the per-epoch live_state.positions list.

        The snapshot reflects state at the START of the epoch (built before
        the model runs). One epoch lag versus what the model just executed —
        acceptable for the dashboard, refined later if needed.
        """
        with self.conn:
            self.conn.execute(
                "DELETE FROM epoch_positions WHERE model=? AND wallet=? AND epoch=?",
                (model, wallet, epoch),
            )
            for p in positions:
                self.conn.execute(
                    "INSERT INTO epoch_positions(model, wallet, epoch, ts, platform, "
                    "platform_id, chain, currency_amount_usd, investment_count) "
                    "VALUES(?,?,?,?,?,?,?,?,?)",
                    (
                        model, wallet, epoch, ts,
                        p.get("platform") or "",
                        str(p.get("platform_id") or ""),
                        p.get("chain") or "",
                        float(p.get("currency_amount_usd") or 0),
                        p.get("investment_count"),
                    ),
                )

    def write_epoch(
        self,
        *,
        model: str,
        wallet: str,
        epoch: int,
        ts: str,
        total_value_usd: float,
        yield_since_start_usd: float = 0.0,
        gas_spent_usd: float = 0.0,
        tool_calls_used: int,
        action: str | None,
        discovery_score: int | None = None,
        safety_score: int | None = None,
        cost_input_tokens: int | None = None,
        cost_output_tokens: int | None = None,
        rationale: str | None,
        decision: dict | None,
        steps: Iterable[dict] = (),
    ) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO epoch_metrics(model, wallet, epoch, ts, total_value_usd, "
                "yield_since_start_usd, gas_spent_usd, tool_calls_used, action, discovery_score, "
                "safety_score, cost_input_tokens, cost_output_tokens) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    model, wallet, epoch, ts,
                    total_value_usd, yield_since_start_usd, gas_spent_usd,
                    tool_calls_used, action,
                    discovery_score, safety_score,
                    cost_input_tokens, cost_output_tokens,
                ),
            )
            self.conn.execute(
                "INSERT OR REPLACE INTO epoch_decisions(model, wallet, epoch, ts, rationale, decision_json) "
                "VALUES(?,?,?,?,?,?)",
                (model, wallet, epoch, ts, rationale, json.dumps(decision) if decision else None),
            )
            self.conn.execute(
                "DELETE FROM step_executions WHERE model=? AND wallet=? AND epoch=?",
                (model, wallet, epoch),
            )
            for s in steps:
                self.conn.execute(
                    "INSERT INTO step_executions(model, wallet, epoch, step_order, type, "
                    "investment_id, from_token, to_token, from_chain, to_chain, amount_human, "
                    "status, tx_hash, duration_s, rationale) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        model, wallet, epoch,
                        s.get("order"), s.get("type"),
                        s.get("investment_id"),
                        s.get("from_token"), s.get("to_token"),
                        s.get("from_chain"), s.get("to_chain"),
                        s.get("amount_human"),
                        s.get("status", "planned"),
                        s.get("tx_hash"),
                        s.get("duration_s"),
                        s.get("rationale"),
                    ),
                )

    def upsert_external_model(
        self,
        *,
        id: str,
        address: str,
        name: str,
        short: str | None = None,
        org: str | None = None,
        color: str | None = None,
        start_balance: float = 100.0,
    ) -> None:
        """Register a new external entrant or overwrite an existing one with the same id."""
        with self.conn:
            self.conn.execute(
                "INSERT INTO external_models(id, address, name, short, org, color, start_balance, registered_at) "
                "VALUES(?,?,?,?,?,?,?, CURRENT_TIMESTAMP) "
                "ON CONFLICT(id) DO UPDATE SET "
                "  address=excluded.address, name=excluded.name, short=excluded.short, "
                "  org=excluded.org, color=excluded.color, start_balance=excluded.start_balance, "
                "  registered_at=CURRENT_TIMESTAMP",
                (id, address, name, short, org, color, start_balance),
            )

    def list_external_models(self) -> list[dict]:
        cur = self.conn.execute("SELECT * FROM external_models ORDER BY id")
        return [dict(r) for r in cur]

    def get_history(
        self,
        model: str,
        wallet: str,
        last_n: int = 5,
        before_epoch: int | None = None,
    ) -> list[dict]:
        """Return the last_n epoch decisions for a (model, wallet), most recent first."""
        if before_epoch is None:
            cur = self.conn.execute(
                "SELECT m.epoch, m.ts, m.action, m.total_value_usd, m.yield_since_start_usd, "
                "m.tool_calls_used, d.rationale, d.decision_json "
                "FROM epoch_metrics m LEFT JOIN epoch_decisions d "
                "  ON d.model=m.model AND d.wallet=m.wallet AND d.epoch=m.epoch "
                "WHERE m.model=? AND m.wallet=? ORDER BY m.epoch DESC LIMIT ?",
                (model, wallet, last_n),
            )
        else:
            cur = self.conn.execute(
                "SELECT m.epoch, m.ts, m.action, m.total_value_usd, m.yield_since_start_usd, "
                "m.tool_calls_used, d.rationale, d.decision_json "
                "FROM epoch_metrics m LEFT JOIN epoch_decisions d "
                "  ON d.model=m.model AND d.wallet=m.wallet AND d.epoch=m.epoch "
                "WHERE m.model=? AND m.wallet=? AND m.epoch<? ORDER BY m.epoch DESC LIMIT ?",
                (model, wallet, before_epoch, last_n),
            )
        rows: list[dict] = []
        for r in cur:
            row = dict(r)
            if row.get("decision_json"):
                try:
                    row["decision"] = json.loads(row["decision_json"])
                except json.JSONDecodeError:
                    row["decision"] = None
            row.pop("decision_json", None)
            rows.append(row)
        return rows
