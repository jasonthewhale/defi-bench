"""MCP tool schema translation + result post-processing."""
from __future__ import annotations

import json
import subprocess
from typing import Any

from .config import TOOL_RESULT_CHAR_CAP

WALLET_CONTRACT_CALL = "wallet_contract_call"

LOCAL_TOOLS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": WALLET_CONTRACT_CALL,
            "description": (
                "Sign and broadcast an on-chain transaction. Use this AFTER calling a "
                "calldata builder (defi_invest, defi_withdraw, swap_swap, swap_approve, "
                "cross_chain_*) to actually execute the tx. Pass `to` (contract address) "
                "and `input_data` (hex calldata) from the builder's response. Returns "
                "the tx hash on success."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "to": {"type": "string", "description": "Contract address to call"},
                    "chain": {"type": "string", "description": "Chain name, e.g. 'base', 'arbitrum'"},
                    "input_data": {"type": "string", "description": "Hex-encoded calldata (0x...)"},
                    "amt": {"type": "string", "description": "Native token amount in minimal units. Default '0'."},
                    "gas_limit": {"type": "string", "description": "Optional gas limit override"},
                    "mev_protection": {"type": "boolean", "description": "Optional MEV protection flag"},
                },
                "required": ["to", "chain", "input_data"],
            },
        },
    },
]


def mcp_to_openai(tools: list[dict]) -> list[dict]:
    """LiteLLM normalizes everything to OpenAI tool format internally."""
    return [
        {
            "type": "function",
            "function": {
                "name": t["name"],
                "description": (t.get("description") or "")[:1024],
                "parameters": t.get("inputSchema") or {"type": "object", "properties": {}},
            },
        }
        for t in tools
    ]


def call_wallet_contract(args: dict, *, sender: str) -> dict:
    """Sign + broadcast via `onchainos wallet contract-call --force --from <sender>`.

    `sender` is the EVM address bound to the current model; the harness pins it
    so the CLI signs with the right account regardless of any `from` the model
    passed in args.
    """
    cmd = ["onchainos", "wallet", "contract-call", "--force"]
    cmd += ["--to", str(args.get("to", ""))]
    cmd += ["--chain", str(args.get("chain", ""))]
    cmd += ["--from", sender]
    if args.get("input_data"):
        cmd += ["--input-data", str(args["input_data"])]
    if args.get("amt"):
        cmd += ["--amt", str(args["amt"])]
    if args.get("gas_limit"):
        cmd += ["--gas-limit", str(args["gas_limit"])]
    if args.get("mev_protection"):
        cmd += ["--mev-protection"]

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        text = proc.stdout or ""
        if proc.returncode != 0:
            err = proc.stderr or "non-zero exit"
            return {"isError": True, "content": [{"type": "text", "text": f"contract-call failed (exit {proc.returncode}): {err.strip()[:1500]}\nstdout: {text[:1000]}"}]}
        return {"content": [{"type": "text", "text": text}]}
    except subprocess.TimeoutExpired:
        return {"isError": True, "content": [{"type": "text", "text": "contract-call timed out after 180s"}]}
    except Exception as e:
        return {"isError": True, "content": [{"type": "text", "text": f"{type(e).__name__}: {e}"}]}


def serialize_result(result: Any) -> str:
    """Render an MCP tool result as a string suitable for a tool-message payload.

    MCP results follow `{ content: [ {type: "text", text: "..."} ], isError: bool }`.
    We collapse the content array to plain text and cap total length.
    """
    if isinstance(result, dict) and "content" in result:
        parts: list[str] = []
        for item in result.get("content", []):
            if isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")))
            else:
                parts.append(json.dumps(item, default=str))
        text = "\n".join(parts)
        if result.get("isError"):
            text = f"[tool error] {text}"
    else:
        text = json.dumps(result, default=str)

    if len(text) > TOOL_RESULT_CHAR_CAP:
        text = text[:TOOL_RESULT_CHAR_CAP] + f"\n... [truncated to {TOOL_RESULT_CHAR_CAP} chars]"
    return text
