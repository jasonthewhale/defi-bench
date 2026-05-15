"""Single-epoch agent loop using LiteLLM."""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

import litellm

litellm.drop_params = True  # silently drop sampling params a provider doesn't support (e.g. seed on anthropic)

_RETRYABLE_SUBSTRINGS = (
    "OAuth authentication is currently not allowed",
    "overloaded",
    "rate_limit",
    "rate limit",
    "temporarily rate",
    "Service is temporarily rate limited",
    "Connection reset",
    "Connection aborted",
)


def _completion_with_retry(*, max_attempts: int = 9, **kwargs):
    """Retry on transient proxy/rate-limit errors.

    Backoff 1,2,4,8,16,32,60,60,60 s (~4 min total). Anthropic's
    "Service is temporarily rate limited" window can outlast a tighter
    budget, and a missed epoch puts the model permanently behind on the
    benchmark — so we err on the side of waiting it out.
    """
    last_exc: Exception | None = None
    for attempt in range(max_attempts):
        try:
            return litellm.completion(**kwargs)
        except Exception as e:
            msg = str(e)
            last_exc = e
            if attempt + 1 == max_attempts or not any(s in msg for s in _RETRYABLE_SUBSTRINGS):
                raise
            time.sleep(min(2 ** attempt, 60))
    raise last_exc  # unreachable

from .config import MAX_TOOL_CALLS, sampling_for
from .mcp_client import MCPClient
from .prompts import state_message, system_prompt
from .tools import LOCAL_TOOLS, WALLET_CONTRACT_CALL, call_wallet_contract, mcp_to_openai, serialize_result


@dataclass
class EpochResult:
    decision: Optional[dict]
    raw_text: Optional[str]
    tool_calls_used: int
    tool_log: list[dict] = field(default_factory=list)
    cost: dict = field(default_factory=dict)
    messages: list[dict] = field(default_factory=list)
    tool_results: list[dict] = field(default_factory=list)


def _bridge_anthropic_env() -> None:
    """Map CLAUDE_*/ANTHROPIC_BASE_URL onto the env names LiteLLM expects."""
    if os.environ.get("CLAUDE_API_KEY") and not os.environ.get("ANTHROPIC_API_KEY"):
        os.environ["ANTHROPIC_API_KEY"] = os.environ["CLAUDE_API_KEY"]
    base = os.environ.get("CLAUDE_BASE_URL") or os.environ.get("ANTHROPIC_BASE_URL")
    if base and not os.environ.get("ANTHROPIC_API_BASE"):
        os.environ["ANTHROPIC_API_BASE"] = base


def _extract_json(text: str) -> dict | None:
    if not text:
        return None
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    candidate = fence.group(1) if fence else text
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        return json.loads(candidate[start : end + 1])
    except json.JSONDecodeError:
        return None


def run_epoch(
    *,
    model: str,
    wallet_address: str,
    state: dict,
    mcp: MCPClient,
    tool_logger: Optional[Callable[[int, str, dict, Any], None]] = None,
) -> EpochResult:
    _bridge_anthropic_env()

    raw_tools = mcp.list_tools()
    tools = mcp_to_openai(raw_tools) + LOCAL_TOOLS

    messages: list[dict] = [
        {"role": "system", "content": system_prompt(wallet_address)},
        {"role": "user", "content": state_message(state)},
    ]

    tool_calls_used = 0
    tool_log: list[dict] = []
    tool_results: list[dict] = []
    decision_text: str | None = None
    last_usage: dict = {}

    while True:
        resp = _completion_with_retry(
            model=model,
            messages=messages,
            tools=tools,
            **sampling_for(model),
        )
        choice = resp.choices[0]
        msg = choice.message
        if getattr(resp, "usage", None):
            last_usage = {
                "input_tokens": getattr(resp.usage, "prompt_tokens", 0),
                "output_tokens": getattr(resp.usage, "completion_tokens", 0),
            }

        assistant_msg: dict[str, Any] = {"role": "assistant", "content": msg.content or ""}
        tcs = getattr(msg, "tool_calls", None) or []
        if tcs:
            assistant_msg["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.function.name, "arguments": tc.function.arguments or "{}"},
                }
                for tc in tcs
            ]
        messages.append(assistant_msg)

        if not tcs:
            decision_text = msg.content
            break

        for tc in tcs:
            name = tc.function.name
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}

            tool_calls_used += 1

            try:
                if name == WALLET_CONTRACT_CALL:
                    result = call_wallet_contract(args, sender=wallet_address)
                    error = None if not result.get("isError") else result["content"][0].get("text")
                else:
                    result = mcp.call(name, args)
                    error = None
            except Exception as e:
                result = {"isError": True, "content": [{"type": "text", "text": str(e)}]}
                error = str(e)

            tool_log.append({"seq": tool_calls_used, "name": name, "args": args, "error": error})
            serialized = serialize_result(result)
            tool_results.append(
                {
                    "seq": tool_calls_used,
                    "tool_call_id": tc.id,
                    "name": name,
                    "args": args,
                    "result": serialized,
                    "error": error,
                }
            )
            if tool_logger:
                tool_logger(tool_calls_used, name, args, result)

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": serialized,
                }
            )

        if tool_calls_used >= MAX_TOOL_CALLS:
            messages.append(
                {
                    "role": "user",
                    "content": "Tool call budget exhausted. Output your final decision JSON now, with no additional tool calls.",
                }
            )
            final = _completion_with_retry(model=model, messages=messages, **sampling_for(model))
            decision_text = final.choices[0].message.content
            if getattr(final, "usage", None):
                last_usage = {
                    "input_tokens": last_usage.get("input_tokens", 0)
                    + getattr(final.usage, "prompt_tokens", 0),
                    "output_tokens": last_usage.get("output_tokens", 0)
                    + getattr(final.usage, "completion_tokens", 0),
                }
            break

    return EpochResult(
        decision=_extract_json(decision_text or ""),
        raw_text=decision_text,
        tool_calls_used=tool_calls_used,
        tool_log=tool_log,
        cost=last_usage,
        messages=messages,
        tool_results=tool_results,
    )
