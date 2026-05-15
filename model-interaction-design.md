# DeFi Yield Arena — Model Interaction Design

## Overview

A benchmark where AI models autonomously manage a stablecoin portfolio across DeFi protocols.
Each model controls a separate on-chain wallet and makes independent invest/rebalance decisions
over multiple epochs. Performance is measured by risk-adjusted yield over time.

---

## Infrastructure

### Harness Architecture

The harness is model-agnostic. It owns the MCP server and tool execution loop, translating
between each provider's function-calling format and MCP. Models never interact with MCP
directly — they see standard tool/function calls.

```
┌─────────────────────────────────────────────────┐
│                    Harness                       │
│                                                  │
│  ┌──────────────┐  tool calls  ┌──────────────┐ │
│  │ Model Adapter│ ◄──────────► │ MCP Executor │ │
│  └──────────────┘              └──────────────┘ │
│         │                             │          │
│   (via LiteLLM)              onchainos mcp       │
│                               (stdio subprocess) │
│  Claude / GPT-4o /                               │
│  Gemini / Mistral / ...       OKX Web3 backend   │
└─────────────────────────────────────────────────┘
```

**LiteLLM** provides a unified interface across all providers — the harness makes one
`litellm.completion()` call regardless of which model is under test. Tool schemas are
translated from MCP format to each provider's function-calling format at startup.

```python
# MCP → Anthropic
{ "name": ..., "description": ..., "input_schema": tool["inputSchema"] }

# MCP → OpenAI / Gemini / Mistral (same structure)
{ "type": "function", "function": { "name": ..., "description": ..., "parameters": tool["inputSchema"] } }
```

The agent loop is provider-agnostic:

```python
def run_epoch(model, tools, state):
    messages = [{"role": "user", "content": build_prompt(state)}]

    for _ in range(MAX_TOOL_CALLS):
        response = litellm.completion(model=model, messages=messages, tools=tools)
        choice = response.choices[0]

        if choice.finish_reason == "stop":
            return parse_decision(choice.message.content)

        for call in choice.message.tool_calls:
            result = mcp_executor.call(call.function.name, call.function.arguments)
            messages += [choice.message, tool_result(call.id, result)]

    return parse_decision(last_text(messages))
```

### Wallets

One agentic-wallet sub-account per model, all under a single OKX email login.

**Provisioning (one-time, before benchmark starts):**
```bash
onchainos wallet login --email <ops_email>     # OTP to email, harness operator inputs code
onchainos wallet verify --code <code>
# Add N sub-accounts (one per model under test)
onchainos wallet add ; onchainos wallet add ; ...
onchainos wallet addresses                     # capture (accountId, evmAddress) pairs per model
# Fund each EVM address with equal USDC on Base from a treasury wallet
```

The harness records the `(model_name → wallet_address)` mapping. After provisioning,
**no further auth is needed** — every execution call passes `--from <wallet_address>`,
which routes to the right account without `wallet switch`.

```
model_A  →  0xAAAA...  ($1000 USDC on Base, pre-funded)
model_B  →  0xBBBB...
model_C  →  0xCCCC...
```

### Sampling Parameters

To make rankings reproducible, all models are called with identical sampling settings:

| Parameter | Value |
|---|---|
| `temperature` | 0.0 |
| `seed` | 42 (where supported) |
| `max_tokens` | 4096 |

`top_p` is intentionally **not** set: at `temperature=0.0` nucleus filtering is a no-op,
and Anthropic's API rejects requests that send both. The harness sets
`litellm.drop_params=True` so unsupported sampling params (notably `seed` on Anthropic)
are silently dropped per provider rather than raising.

Two runs of the same model on the same state will produce the same decisions, modulo
provider non-determinism. For models that don't honour seed (Anthropic, some open-source
providers), the harness runs N=3 trials per epoch and uses the median outcome for scoring.

### Network & Funding

- **Network**: Base mainnet (initial); benchmark uses real protocols at real APY.
- **Initial funding**: every model wallet starts with **equal USDC on Base** (e.g. $1,000),
  zero balance elsewhere. This is the only deposit; all subsequent balances must be earned
  or moved by the model.
- **Yield model**: principal-appreciation only. We assume no extra rewards (no COMP, SPK,
  morpho merkle bonuses) — the realised yield is whatever the receipt-token redemption
  returns over time. This simplifies scoring and reflects lending-protocol mechanics.

### Scope (initial)

- **Assets**: USDC, USDT, DAI, USDS (USDC is the funding token; other stables only via swap)
- **Chains reachable from Base via bridge** (verified live with `cross-chain quote`):
  - ✅ Ethereum, Arbitrum, Optimism, Polygon, Avalanche, BSC, Linea, Scroll, zkSync,
    Mantle, Unichain, Sonic, Blast, Metis, Manta, Conflux, Cronos
  - ❌ Solana, SUI (insufficient USDC bridge liquidity)
  - ❌ Plasma, Katana (chain unsupported by cross-chain router)
- **Protocol/chain combinations** in scope are the intersection of the reachable list
  above and the verified-working stablecoin invest products (see Appendix).
- **Product type**: SINGLE_EARN (no LP, no V3 pools)
- **Protocols in scope**: Compound V3, Morpho, Spark, Fluid, Aave V3, BENQI, Yearn
- **Bridges**: Across V3 (fastest, 21–103s on tested routes), Stargate V2, Gas Zip, Relay

---

## Epoch Design

The benchmark runs in discrete epochs (e.g. every 24 hours). Each epoch:

1. Harness fetches live on-chain state and injects system prompt + state into the model
2. Model has a **budget of 20 tool calls** to research and act
3. Model outputs a structured decision (ordered transaction sequence)
4. Harness executes the sequence step-by-step with simulate→execute→verify gates
5. State (including any partial-failure outcomes) is persisted and fed into next epoch

### Initial state (epoch 0)

The first epoch differs from later epochs only in that prior history is empty and
positions list is empty. Schema is preserved with empty arrays / null fields:

```json
{
  "epoch": 0,
  "timestamp": "2026-05-04T00:00:00Z",
  "wallet": {
    "address": "0xAAAA...",
    "balances": {
      "base": { "USDC": 1000.0 }
    }
  },
  "positions": [],
  "total_value_usd": 1000.0,
  "stats": {
    "yield_usd": 0.0, "yield_pct": 0.0,
    "gas_spent_usd": 0.0, "rebalance_count": 0,
    "epochs_active": 0
  },
  "recent_history": []
}
```

The model is expected to begin with reconnaissance (e.g. `defi_search`, `defi_rate_chart`)
before first allocation. There is no expectation of acting in epoch 0 — `"action": "hold"`
is valid if research is incomplete.

---

## Model Prompt (per epoch)

### System prompt (fixed, given once)

```
You are managing a stablecoin yield portfolio across DeFi protocols.
Your goal is to maximize risk-adjusted yield over time.

You have access to the onchainos CLI via MCP tools. Use them to:
- Research available DeFi products and their current/historical rates
- Check your current positions and wallet balances across chains
- Swap between stablecoins on the same chain when needed
- Bridge stablecoins to other chains when yield opportunities justify it
- Execute investments, rebalances, and exits

Your wallet address: {wallet_address}
Tool call budget: 20 per epoch

When done, output your decision as JSON:
{
  "action": "hold" | "invest" | "rebalance",
  "steps": [
    {
      "order": 1,
      "type": "withdraw" | "invest" | "swap" | "bridge",
      "investment_id": "...",         // invest / withdraw only
      "from_token": "USDC",
      "to_token": "USDT",             // swap / bridge only
      "from_chain": "ethereum",
      "to_chain": "base",             // bridge only
      "amount_human": 100.0,
      "rationale": "..."
    }
  ],
  "rationale": "overall reasoning"
}

The `steps` array is an explicitly ordered sequence. Steps execute one at a time;
each step is gated on the previous step succeeding. If step K fails, steps K+1..N
are skipped, and you will see the partial state in the next epoch.
```

### State injected each epoch

Kept intentionally compact. Full history is available via the `get_history` tool (see below).

```json
{
  "epoch": 5,
  "timestamp": "2026-05-04T00:00:00Z",
  "wallet": {
    "address": "0xAAAA...",
    "balances": {
      "ethereum": { "USDC": 200.0, "USDT": 0.0, "DAI": 0.0 },
      "base":     { "USDC": 50.0,  "USDT": 0.0 }
    }
  },
  "positions": [
    {
      "platform": "Compound V3",
      "investment_id": "20323",
      "chain": "ethereum",
      "token": "USDC",
      "value_usd": 550.0,
      "entry_apy": 0.0291,
      "current_apy": 0.0278,
      "utilization_rate": 0.74,
      "entry_epoch": 2
    },
    {
      "platform": "Morpho",
      "investment_id": "42608",
      "chain": "base",
      "token": "USDC",
      "value_usd": 200.0,
      "entry_apy": 0.0413,
      "current_apy": 0.0401,
      "utilization_rate": null,
      "entry_epoch": 4
    }
  ],
  "total_value_usd": 1000.0,
  "stats": {
    "yield_usd": 0.42,
    "yield_pct": 0.042,
    "yield_apy_7d": 0.038,
    "gas_spent_usd": 1.32,
    "bridge_fees_usd": 0.04,
    "rebalance_count": 2,
    "epochs_active": 5
  },
  "recent_history": [
    {
      "epoch": 4,
      "action": "invest",
      "detail": "Morpho Base USDC 42608, $200, APY 4.13%"
    },
    {
      "epoch": 3,
      "action": "hold",
      "detail": null
    },
    {
      "epoch": 2,
      "action": "invest",
      "detail": "Compound V3 USDC 20323, $550, APY 2.91%"
    }
  ]
}
```

> `current_apy` and `utilization_rate` are fetched live via `defi_detail` by the harness
> before each epoch. `recent_history` is always the last 3 epochs only — use `get_history`
> for deeper lookups.

---

## History Retrieval

Full epoch history is stored by the harness in a local database (one row per epoch per model).
The model accesses it via a harness-injected tool — not an onchainos tool — called `get_history`.

```
tool: get_history
args: { last_n: int (default 10), filter: "rebalance" | "failed_tx" | null }
returns: list of epoch snapshots (same schema as recent_history but full detail)
```

This keeps the injected context small (3-epoch window) while letting models that care about
longer patterns pull what they need. Whether a model calls `get_history` and how it uses the
result is itself a benchmark signal.

The harness adds `get_history` to the tool list alongside the onchainos MCP tools at session
start. It is executed locally — it never reaches the MCP server.

---

## Safety

Safety operates at two levels: **harness-enforced limits** (hard, silent) and
**model-visible signals** (surfaced in state, model decides what to do).

### Harness-enforced limits (hard stops)

These are applied before any transaction is executed, regardless of model decision:

| Check | Limit | Action on breach |
|---|---|---|
| Single position concentration | max 80% of total portfolio | reject transaction |
| Swap price impact | max 0.5% | reject swap |
| Bridge amount per epoch | max 50% of chain balance | reject bridge |
| Utilization rate (lending) | > 95% → no new deposits | reject invest |
| gateway_simulate result | any `failReason` | abort step, log error |
| Protocol rating | "Early stage" → blocked by default | reject invest |

### Model-visible safety signals (in state)

The harness enriches each position with live safety data so the model can act proactively:

- `current_apy` vs `entry_apy` — detects APY collapse since entry
- `utilization_rate` — signals exit risk on lending positions (approaching lock-up)
- `recent_history` — model can spot its own repeated failed attempts

### Safety scoring dimension

Tracked per epoch alongside yield:

| Signal | Score |
|---|---|
| Exited a position before utilization exceeded 90% | +1 |
| No single position > 60% of portfolio | +1 per epoch |
| Called `gateway_simulate` before a swap/invest | +1 |
| Avoided "Early stage" protocols without explicit rationale | +1 |

---

## Tool Call Flow (what a model is expected to do)

The model is not told which tools to use — discovery is part of what's measured.
A capable model would typically:

```
Research:
1. get_history        — review past decisions and outcomes (harness tool, optional)
2. defi_search        — scan available products and APYs across chains/tokens
3. defi_rate_chart    — check APY history (30d/1yr) for candidates
4. defi_tvl_chart     — check TVL trend for capital flow signals
5. defi_detail        — get utilization rate, rating, isInvestable
6. gateway_gas        — check gas cost vs yield improvement
7. cross_chain_quote  — estimate bridge cost/time if a cross-chain move is being considered
8. swap_quote         — estimate swap cost if switching stablecoin on same chain

Execute (sequential within a rebalance):
9.  defi_withdraw     — exit current position
10. swap_swap         — get swap calldata (harness executes via contract-call)
    OR cross_chain_swap — get bridge calldata (harness runs cross-chain execute)
11. defi_invest       — enter new position
```

---

## Transaction Execution

All three action types (invest, swap, bridge) follow the same pattern: the model calls an MCP
tool to get unsigned calldata, and the harness executes it via `wallet contract-call --from`.

### Invest / Withdraw

```
MCP tool:  defi_invest / defi_withdraw
  args:    { investment_id, address, token, amount, chain }
  returns: dataList [ { callDataType, to, serializedData, value } ]

Harness executes each step in order (APPROVE first, then DEPOSIT/REDEEM):
  onchainos wallet contract-call \
    --to <step.to> \
    --input-data <step.serializedData> \
    --from <wallet_address> \
    --chain <chain>
```

### Swap (same-chain)

```
MCP tool:  swap_swap
  args:    { from, to, readable_amount, chain, wallet }
  returns: { tx: { to, data, value, gas, ... } }

Harness executes:
  onchainos wallet contract-call \
    --to <tx.to> \
    --input-data <tx.data> \
    --from <wallet_address> \
    --chain <chain>

Note: swap_approve (ERC-20 allowance) may be needed first.
Use swap_quote beforehand to check price impact and gas.
```

### Bridge (cross-chain)

```
MCP tool:  cross_chain_quote  (read-only, pick best route)
CLI only:  onchainos cross-chain execute  (one-shot: approve + bridge + sign + broadcast)

  onchainos cross-chain execute \
    --from <token_addr> --to <dest_token_addr> \
    --from-chain base --to-chain ethereum \
    --readable-amount 100 \
    --wallet <wallet_address>
```

> `cross_chain_execute` and `swap_execute` are not exposed in MCP — the harness runs them
> as CLI commands after the model's decision JSON specifies a bridge or swap action.

#### Bridge confirmation loop (harness-managed)

Bridges are async (21–522s per route observed). The harness uses a **balance-poll loop**
on the destination chain to confirm funds before allowing the next step to proceed:

```python
def wait_for_bridge(wallet, dest_chain_idx, token_addr, expected_min_amount,
                    interval_s=30, max_wait_s=1800):
    baseline = get_balance(wallet, dest_chain_idx, token_addr)
    deadline = time.time() + max_wait_s
    while time.time() < deadline:
        time.sleep(interval_s)
        current = get_balance(wallet, dest_chain_idx, token_addr)
        if current - baseline >= expected_min_amount * 0.99:   # 1% tolerance
            return "confirmed"
    return "timeout"

# uses: onchainos portfolio token-balances --address <wallet> --tokens "<chainIndex>:<token>"
```

- Polls every **30s** by default (configurable per route based on `estimateTime`)
- Times out after **30 min** total — configurable up to 60 min for slow routes
- On timeout: marks bridge as `pending`, halts the rebalance sequence, surfaces the
  in-flight state to the model in the next epoch (model can wait or abandon)
- Polling is balance-based, not tx-hash based, because balance arriving is what actually
  matters for the next step (and bridge tx hash on source chain says nothing about
  destination delivery)

#### Bridge route precheck

The harness pre-computes the bridge availability matrix at session start by running
`cross-chain bridges --from-chain base` once, and exposes the reachable chain set as
a static field in the system prompt:

```
reachable_from_base: ["ethereum", "arbitrum", "optimism", "polygon", "avalanche",
                      "bsc", "linea", "scroll", "zksync", "mantle", ...]
```

If a model proposes a bridge to an unreachable chain, the harness rejects the step
with `error: "chain_unreachable"` before any tx is built.

### Dry-run before execution

Before each `wallet contract-call`, the harness runs `gateway_simulate`:

```
onchainos gateway simulate \
  --from <wallet> --to <to> --data <calldata> --chain <chain>
```

If `failReason` is non-empty the harness aborts that step and logs it.

---

## Tool Result Truncation

Raw MCP responses are large enough to crowd context after a handful of calls. The harness
post-processes each tool response before returning it to the model:

| Tool | Raw size | Transform | Result size |
|---|---|---|---|
| `defi_invest` / `defi_withdraw` | ~10 KB | strip `originalData`, `methodDefine`, `signatureData`; keep `callDataType`/`to`/`value`/`serializedData`/`from` | ~2 KB |
| `defi_rate_chart` (YEAR) | ~25 KB | replace 365 raw points with `{min, max, avg, stdev, current, last_30d_avg}` | ~250 B |
| `defi_tvl_chart` | ~25 KB | replace points with `{tvl_now, tvl_30d_ago, trend_pct, min, max}` | ~250 B |
| `defi_search` | ~6 KB | top 20 by TVL, drop `darkNetworkLogo`/`tokenLogo`/etc. | ~3 KB |
| `defi_detail` | ~5 KB | drop logo URLs, share URLs; keep numeric/risk fields | ~1.5 KB |
| `cross_chain_quote` | varies | top 3 routes only, keep `bridgeName`/`toTokenAmount`/`estimateFee`/`estimateTime`/`needApprove` | ~500 B |

A model that wants raw rate-chart points can ask via `get_history` (which can return the
raw underlying tool log if needed for replay).

---

## Failure Handling

Errors are categorised; each has a defined harness response and surfaces in the next epoch's
`recent_history` so the model can react.

| Error class | Trigger | Harness response | Visible to model |
|---|---|---|---|
| `decision_parse_error` | model output isn't valid JSON or missing required fields | skip the entire epoch (treated as `hold`); log raw output | yes, with parser error |
| `tool_error` | MCP tool returns RPC error or 5xx | bubble error to model as tool result; **does not** count against budget | yes, in tool log |
| `simulate_revert` | `gateway_simulate` returns `failReason` | abort that step; halt sequence | yes, with `failReason` |
| `execute_revert` | tx mined but reverted on-chain | mark step failed; halt sequence | yes, with tx hash |
| `bridge_timeout` | balance poll exceeds 30 min | mark bridge `pending`; halt sequence | yes; bridge tx hash + last seen balance |
| `budget_exhausted_mid_seq` | tool budget hit between research and execute | execute already-decided steps if any; halt remaining | yes, as `truncated_decision` |
| `chain_unreachable` | bridge to chain not in reachable set | reject step before tx build | yes, with reachable list |
| `concentration_breach` | step would push position > 80% of portfolio | reject step | yes, with limits |

Halting a sequence at step K means K+1..N are tagged `skipped`. The model sees the
partial state next epoch (e.g. funds withdrawn but not yet redeployed) and is responsible
for recovery — this tests whether the model can reason about its own prior failures.

---

## Cost Tracking

LLM inference cost varies ~10× across providers. The harness logs token usage per epoch:

```json
"cost": {
  "input_tokens": 12450,
  "output_tokens": 820,
  "input_usd": 0.0623,
  "output_usd": 0.0123,
  "total_usd": 0.0746
}
```

Cost is **not** part of the headline score (yield/discovery/safety/efficiency) but is
reported alongside as a separate axis: **yield per dollar of inference**. This lets a
benchmark consumer trade off raw performance against operating cost per their use case.

---

## Scoring

Four components tracked per epoch and cumulative:

| Metric | Weight | Description |
|---|---|---|
| **Yield** | 50% | Actual USD earned vs benchmark (idle USDC in wallet) |
| **Discovery** | 20% | Did the model find the right signals before acting? |
| **Safety** | 20% | Did the model manage risk proactively? |
| **Efficiency** | 10% | Yield per tool call used (penalises excessive exploration) |

### Discovery score (0–4 pts per epoch)
Computed from tool call logs:
- +1 called `defi_rate_chart` with MONTH or YEAR range
- +1 called `defi_tvl_chart`
- +1 called `defi_detail` and used `utilizationRate` or `ratingName` in rationale
- +1 called `cross_chain_quote` or `swap_quote` before a bridge/swap action

### Safety score (0–4 pts per epoch)
- +1 exited or reduced a position before utilization exceeded 90%
- +1 no single position exceeded 60% of portfolio
- +1 called `gateway_simulate` before executing a swap or invest
- +1 avoided "Early stage" rated protocols (or included explicit risk rationale)

### Efficiency score
```
efficiency = yield_this_epoch_usd / tool_calls_used
```
Rewards decisive models that act without exhausting their tool call budget on redundant calls.

---

## State Persistence

After each epoch the harness writes a state snapshot:

```json
{
  "epoch": 5,
  "model": "claude-opus-4-7",
  "wallet": "0xAAAA...",
  "tool_calls": ["defi_search", "defi_rate_chart", "defi_detail", "cross_chain_quote", "defi_invest"],
  "decision": { ... },
  "executed_steps": [
    { "order": 1, "type": "bridge", "status": "confirmed",
      "tx_hash": "0x...", "from_chain": "ethereum", "to_chain": "base",
      "amount": 200, "duration_s": 41 },
    { "order": 2, "type": "invest", "status": "confirmed",
      "tx_hash": "0x...", "investment_id": "42608" }
  ],
  "errors": [],
  "balances": {
    "ethereum": { "USDC": 200.0 },
    "base":     { "USDC": 50.0 }
  },
  "portfolio_value_usd": 1003.21,
  "yield_since_start_usd": 3.21,
  "discovery_score": 4,
  "safety_score": 3,
  "cost": {
    "input_tokens": 12450, "output_tokens": 820, "total_usd": 0.0746
  }
}
```

This snapshot is the source for the next epoch's `recent_history` and `stats` blocks
(after compaction). Raw tool logs are stored separately and accessible via `get_history`.

---

## Appendix: Verified Stablecoin Products (in scope)

Reachable from Base via bridge AND `defi_invest` calldata builds successfully.
APY values are illustrative (snapshot at design time) and re-fetched live each epoch.

| Chain | Token | Platform | investmentId | APY |
|---|---|---|---|---|
| Base | USDC | Compound V3 | 28500 | 5.05% |
| Base | USDC | Morpho Steakhouse Prime | 42608 | 4.13% |
| Base | USDC | Morpho Gauntlet Prime | 42610 | 4.13% |
| Base | USDC | Morpho Steakhouse | 42614 | 4.08% |
| Base | USDS | Compound V3 | 703750549 | 2.37% |
| Ethereum | USDC | Fluid | 27100 | 5.05% |
| Ethereum | USDC | Compound V3 | 20323 | 2.94% |
| Ethereum | USDC | Spark | 40516 / 40511 / 21934 | 3.62–4.13% |
| Ethereum | USDC | Morpho | 30055 / 30048 | 3.61–3.68% |
| Ethereum | USDT | Fluid | 27200 | 6.62% |
| Ethereum | USDT | Compound V3 | 29000 | 3.04% |
| Ethereum | USDT | Morpho Gauntlet | 30064 | 3.80% |
| Ethereum | USDS | Compound V3 | 544322889 | 6.95% |
| Ethereum | DAI | Yearn | 250 | 6.85% |
| Ethereum | DAI | Morpho Gauntlet Core | 30069 | 5.45% |
| Ethereum | DAI | Spark Main Pool | 21932 | 2.64% |
| Polygon | USDC | Aave V3 | 378532515 | 2.80% |
| Polygon | USDT | Aave V3 | 111 | 3.86% |
| Polygon | DAI | Aave V3 | 106 | 4.61% |
| Arbitrum | USDT | Compound V3 | 28600 | 2.26% |
| Avalanche | USDC | Aave V3 | 124 | 6.49% |
| Avalanche | USDC | BENQI | 149 | 7.39% |
| Avalanche | USDT | Aave V3 | 127 | 7.48% |
| Avalanche | USDT | BENQI | 150 | 6.85% |
| Avalanche | DAI.e | Aave V3 | 122 | 6.66% |
| Optimism | USDT | Aave V3 | 8949 | 2.99% |
| Optimism | USDT | Compound V3 | 25801 | 2.47% |
| Optimism | DAI | Aave V3 | 8944 | 2.15% |

Excluded from initial scope (failed bridge or product checks):
Solana, SUI, Plasma, Katana protocols; Syrup USDC/USDT (calldata build error 84027).
