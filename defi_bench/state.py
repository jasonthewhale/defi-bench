"""Per-epoch state builder.

`epoch_zero_state` returns a synthetic starting state for offline tests.
`live_state` queries onchainos via MCP for actual balances + DeFi positions
and merges in rolling history pulled from the local DB.
"""
from __future__ import annotations

import json
import urllib.request
from datetime import datetime, timezone
from typing import Any

from .config import ALLOWED_CHAINS, GAS_SYMBOLS, HOME_CHAIN, INITIAL_USDC, STABLE_SYMBOLS

_STABLE_UPPER = {s.upper() for s in STABLE_SYMBOLS}

# Cross-check stable balances on HOME_CHAIN against on-chain truth. OKX
# portfolio_all_balances intermittently drops small stable entries from its
# response while the underlying ERC20 balance is unchanged — see the 2026-05-12
# 16:00→2026-05-13 14:00 incident where $1 of base-USDC went missing from
# opus/sonnet snapshots without any on-chain transfer. RPC balanceOf is
# authoritative, so we patch it in after building balances from the API.
_HOME_RPC = "https://base.publicnode.com"
_HOME_STABLES = [
    # (symbol, contract, decimals)
    ("USDC", "0x833589fcd6edb6e08f4c7c32d4f71b54bda02913", 6),
]

# chainIndex (numeric) -> friendly name used in ALLOWED_CHAINS / prompt.
CHAIN_INDEX_TO_NAME = {
    "1": "ethereum",
    "10": "optimism",
    "56": "bsc",
    "137": "polygon",
    "196": "xlayer",
    "8453": "base",
    "42161": "arbitrum",
    "43114": "avalanche",
}


def epoch_zero_state(wallet_address: str, initial_usdc: float = INITIAL_USDC) -> dict:
    return {
        "epoch": 0,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "wallet": {
            "address": wallet_address,
            "balances": {HOME_CHAIN: {"USDC": initial_usdc}},
        },
        "positions": [],
        "total_value_usd": initial_usdc,
        "stats": {
            "yield_usd": 0.0,
            "yield_pct": 0.0,
            "gas_spent_usd": 0.0,
            "rebalance_count": 0,
            "epochs_active": 0,
        },
        "recent_history": [],
    }


class MCPCallError(RuntimeError):
    """MCP returned a non-JSON payload — usually an upstream API error string
    like 'API error (code=53017): ... Authorization has expired'. Raised so
    callers can skip recording a snapshot instead of silently writing $0."""


def _parse_mcp_text(result: Any) -> Any:
    """MCP results wrap JSON in {content:[{type:'text',text:...}]}; unwrap and parse.

    Raises MCPCallError if the payload isn't JSON — see the 2026-05-14 auth-expiry
    incident, where the upstream API started returning error strings and the
    harness happily recorded $1 snapshots for 15 hours.
    """
    if not isinstance(result, dict) or "content" not in result:
        return result
    parts = [c.get("text", "") for c in result["content"] if c.get("type") == "text"]
    raw = "\n".join(parts)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        raise MCPCallError(raw.strip() or "empty MCP response")


def _rpc_balance_of(address: str, contract: str, decimals: int) -> float | None:
    sel = "0x70a08231" + address[2:].lower().rjust(64, "0")
    body = json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": "eth_call",
        "params": [{"to": contract, "data": sel}, "latest"],
    }).encode()
    req = urllib.request.Request(
        _HOME_RPC, data=body,
        headers={"Content-Type": "application/json", "User-Agent": "defi-bench/1.0"},
    )
    try:
        r = json.loads(urllib.request.urlopen(req, timeout=10).read())
    except Exception:
        return None
    res = r.get("result")
    if not isinstance(res, str):
        return None
    return int(res, 16) / (10 ** decimals)


def _patch_home_stables_from_rpc(address: str, balances: dict[str, list[dict]]) -> None:
    """Ensure HOME_CHAIN stable rows match on-chain truth. Mutates `balances`."""
    chain_rows = balances.setdefault(HOME_CHAIN, [])
    by_sym = {(t.get("symbol") or "").upper(): t for t in chain_rows}
    for sym, contract, decimals in _HOME_STABLES:
        rpc_bal = _rpc_balance_of(address, contract, decimals)
        if rpc_bal is None:
            continue
        existing = by_sym.get(sym)
        if existing is None:
            chain_rows.append({
                "symbol": sym, "balance": rpc_bal,
                "usd_value": round(rpc_bal, 4), "token_address": contract,
            })
        elif rpc_bal > existing.get("balance", 0) + 1e-6:
            existing["balance"] = rpc_bal
            existing["usd_value"] = round(rpc_bal, 4)


def _balances_by_chain(token_assets: list[dict]) -> dict[str, list[dict]]:
    """Group portfolio_all_balances tokenAssets by friendly chain name, keep allowed only."""
    out: dict[str, list[dict]] = {}
    allowed = set(ALLOWED_CHAINS)
    for t in token_assets:
        ci = str(t.get("chainIndex"))
        name = CHAIN_INDEX_TO_NAME.get(ci)
        if name is None or name not in allowed:
            continue
        bal = float(t.get("balance") or 0)
        price = float(t.get("tokenPrice") or 0)
        out.setdefault(name, []).append({
            "symbol": t.get("symbol"),
            "balance": bal,
            "usd_value": round(bal * price, 4),
            "token_address": t.get("tokenContractAddress") or "",
        })
    return out


def gas_reserves_usd(balances: dict[str, list[dict]]) -> float:
    """USD value of native gas tokens across all chains. Tracked for
    transparency — not part of benchmark equity."""
    return round(
        sum(
            t.get("usd_value") or 0
            for chain_tokens in balances.values()
            for t in chain_tokens
            if (t.get("symbol") or "").upper() in GAS_SYMBOLS
        ),
        4,
    )


def liquid_stables_usd(balances: dict[str, list[dict]]) -> float:
    """USD of canonical stables held free in wallet (excludes receipt tokens).

    Why not sum all wallet tokens: receipt tokens (cUSDCv3, aTokens, …) sit
    in wallet balances too, but OKX's portfolio_all_balances pins them at
    deposit-time and never refreshes — so reading them here would lose all
    accrued interest. The live underlying value comes from defi_positions
    instead; see positions_total_usd.
    """
    return round(
        sum(
            t.get("usd_value") or 0
            for chain_tokens in balances.values()
            for t in chain_tokens
            if (t.get("symbol") or "").upper() in _STABLE_UPPER
        ),
        4,
    )


def positions_total_usd(positions: list[dict]) -> float:
    """Sum currency_amount_usd across all defi_positions rows."""
    return round(sum(p.get("currency_amount_usd") or 0 for p in positions), 4)


def equity_usd(balances: dict[str, list[dict]], positions: list[dict]) -> float:
    """Benchmark equity = liquid stables + active DeFi positions.

    Gas tokens drop out naturally (not in STABLE_SYMBOLS). Receipt tokens
    drop out too — their live value comes from defi_positions, not from
    the stale wallet-balance row.
    """
    return round(liquid_stables_usd(balances) + positions_total_usd(positions), 4)


def _positions_summary(defi_positions: dict) -> list[dict]:
    """Flatten defi_positions into per-(platform, chain) rows on allowed chains."""
    rows: list[dict] = []
    allowed = set(ALLOWED_CHAINS)
    for acct in (defi_positions or {}).get("walletIdPlatformList", []) or []:
        for plat in acct.get("platformList", []) or []:
            for net in plat.get("networkBalanceList", []) or []:
                ci = str(net.get("chainIndex"))
                name = CHAIN_INDEX_TO_NAME.get(ci)
                if name is None or name not in allowed:
                    continue
                rows.append({
                    "platform": plat.get("platformName"),
                    "platform_id": plat.get("analysisPlatformId"),
                    "chain": name,
                    "currency_amount_usd": float(net.get("currencyAmount") or 0),
                    "investment_count": net.get("investmentCount"),
                })
    return rows


def query_equity(*, wallet_address: str, mcp) -> tuple[float, dict, list[dict]]:
    """Read-only slice of live_state: returns (equity_usd, balances, positions).

    Used by the external-model registration check and the hourly sampler — no
    LLM, no DB history, no transcript writes.
    """
    chains_csv = ",".join(ALLOWED_CHAINS)
    bal_raw = _parse_mcp_text(mcp.call("portfolio_all_balances", {
        "address": wallet_address, "chains": chains_csv,
    }))
    pos_raw = _parse_mcp_text(mcp.call("defi_positions", {
        "address": wallet_address, "chains": chains_csv,
    }))
    token_assets = []
    if isinstance(bal_raw, list) and bal_raw:
        token_assets = bal_raw[0].get("tokenAssets", []) or []
    balances = _balances_by_chain(token_assets)
    _patch_home_stables_from_rpc(wallet_address, balances)
    positions = _positions_summary(pos_raw if isinstance(pos_raw, dict) else {})
    return equity_usd(balances, positions), balances, positions


def live_state(
    *,
    wallet_address: str,
    mcp,
    db,
    model: str,
    epoch_n: int,
    initial_usdc: float = INITIAL_USDC,
    history_n: int = 5,
) -> dict:
    """Build the per-epoch state dict from real onchain data + local history."""
    chains_csv = ",".join(ALLOWED_CHAINS)

    bal_raw = _parse_mcp_text(mcp.call("portfolio_all_balances", {
        "address": wallet_address, "chains": chains_csv,
    }))
    pos_raw = _parse_mcp_text(mcp.call("defi_positions", {
        "address": wallet_address, "chains": chains_csv,
    }))

    token_assets = []
    if isinstance(bal_raw, list) and bal_raw:
        token_assets = bal_raw[0].get("tokenAssets", []) or []
    balances = _balances_by_chain(token_assets)
    _patch_home_stables_from_rpc(wallet_address, balances)
    positions = _positions_summary(pos_raw if isinstance(pos_raw, dict) else {})

    total_value_usd = equity_usd(balances, positions)
    gas_usd = gas_reserves_usd(balances)

    history = db.get_history(model, wallet_address, last_n=history_n, before_epoch=epoch_n)
    cur = db.conn.execute(
        "SELECT COALESCE(SUM(gas_spent_usd),0), COUNT(*), "
        "       SUM(CASE WHEN action != 'hold' THEN 1 ELSE 0 END) "
        "FROM epoch_metrics WHERE model=? AND wallet=? AND epoch<?",
        (model, wallet_address, epoch_n),
    )
    gas_spent_usd, epochs_active, rebalance_count = cur.fetchone()

    return {
        "epoch": epoch_n,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "wallet": {
            "address": wallet_address,
            "balances": balances,
        },
        "positions": positions,
        "total_value_usd": round(total_value_usd, 4),
        "stats": {
            "initial_principal_usd": initial_usdc,
            "yield_usd": round(total_value_usd - initial_usdc, 4),
            "yield_pct": round((total_value_usd - initial_usdc) / initial_usdc * 100, 4) if initial_usdc else 0.0,
            "gas_spent_usd": round(float(gas_spent_usd or 0), 4),
            "gas_reserves_usd": gas_usd,
            "rebalance_count": int(rebalance_count or 0),
            "epochs_active": int(epochs_active or 0),
        },
        "recent_history": history,
    }
