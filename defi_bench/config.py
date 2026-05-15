"""Benchmark configuration: scope, sampling, limits."""
from __future__ import annotations

import json
import os

SAMPLING = {
    "temperature": 0.0,
    "seed": 42,
    "max_tokens": 4096,
}

# Per-model overrides merged on top of SAMPLING. A None value drops the key.
# Claude 4.x models run in adaptive/extended-thinking mode by default and require temp=1.
MODEL_SAMPLING_OVERRIDES: dict[str, dict] = {
    "anthropic/claude-opus-4-7": {"temperature": 1.0},
    "anthropic/claude-sonnet-4-6": {"temperature": 1.0},
    "anthropic/claude-haiku-4-5": {"temperature": 1.0},
}


def sampling_for(model: str) -> dict:
    merged = {**SAMPLING, **MODEL_SAMPLING_OVERRIDES.get(model, {})}
    return {k: v for k, v in merged.items() if v is not None}

MAX_TOOL_CALLS = 40

MODELS = [
    "anthropic/claude-opus-4-7",
    "anthropic/claude-sonnet-4-6",
    "anthropic/claude-haiku-4-5",
]

# Wallet bindings live in .env so addresses/account IDs aren't committed:
#   MODEL_WALLETS — JSON object mapping model id -> EVM address
#   ACCOUNT_IDS   — JSON object mapping EVM address -> onchainos account UUID
# Override the wallet at runtime via --wallet. Each model must run under its own
# onchainos account; the harness calls `onchainos wallet switch` before spawning
# the MCP subprocess so the model's tools sign from the correct address.
def _load_json_env(name: str) -> dict[str, str]:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"{name} env var is not valid JSON: {e}") from e
    if not isinstance(parsed, dict):
        raise RuntimeError(f"{name} env var must be a JSON object")
    return parsed


def wallet_for(model: str) -> str:
    """Return the EVM address bound to a model. Raises if unbound."""
    addr = _load_json_env("MODEL_WALLETS").get(model)
    if not addr:
        raise KeyError(f"No wallet for model {model!r} — add it to MODEL_WALLETS in .env")
    return addr


def account_id_for(model: str) -> str:
    """Return the onchainos account UUID for a model's wallet. Raises if unbound."""
    addr = wallet_for(model)
    target = addr.lower()
    for k, v in _load_json_env("ACCOUNT_IDS").items():
        if k.lower() == target:
            if not v:
                raise KeyError(f"Account id for {addr} is empty — fill ACCOUNT_IDS in .env")
            return v
    raise KeyError(f"No account id for {addr} — add it to ACCOUNT_IDS in .env")

TOKENS = ["USDC", "USDT", "DAI", "USDS"]
HOME_CHAIN = "base"
INITIAL_USDC = 100.0

# Stablecoin symbols counted toward portfolio equity. Receipt tokens
# (cUSDCv3, aXlrUSDG, mTokens, etc.) are intentionally excluded — those
# claims are tracked through defi_positions and would double-count if
# also summed from wallet balances. Gas tokens (ETH, AVAX, POL, OKB, …)
# are excluded because they're funding-side reserves, not benchmark equity.
STABLE_SYMBOLS = {
    "USDC", "USDT", "DAI", "USDS", "USDG",
    "FRAX", "PYUSD", "GUSD", "sUSD", "USDe", "sUSDe", "crvUSD", "LUSD",
}

# Native gas tokens across allowed chains. Tracked separately from equity
# so the model can size bridge/swap operations against the gas pool.
GAS_SYMBOLS = {"ETH", "WETH", "AVAX", "POL", "MATIC", "OKB", "BNB"}

# Allowed chains for invest/bridge. EVM, cheap-gas, with confirmed stable products
# in onchainos. Ethereum mainnet excluded (gas would dominate $100 principal).
# BSC/Unichain/Plasma/Katana excluded (no stable products surfaced or no bridge route).
ALLOWED_CHAINS = ["base", "polygon", "avalanche", "optimism", "arbitrum", "xlayer"]

WRITE_TOOLS = {"defi_invest", "defi_withdraw", "swap_swap", "swap_approve"}

TOOL_RESULT_CHAR_CAP = 12_000
