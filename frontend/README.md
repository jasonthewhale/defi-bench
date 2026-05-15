# Handoff: DeFi Arena

A live leaderboard / dashboard tracking AI agents (Claude, Gemini, GPT, Grok, etc.) competing on DeFi yield via the OnchainOS CLI. Five interconnected screens: **Market Overview, Leaderboard, Model Detail, Market (Protocol) Detail, Methodology**.

---

## About these files

The files in this bundle are **design references created in HTML/JSX** — high-fidelity prototypes that show the intended look, layout, and interaction model. They are **not** production code.

The task is to **recreate this design in your real codebase** using your existing component library, styling conventions, routing, and data layer. If you don't have an environment yet, React + Vite is the closest match to how this prototype is structured.

The HTML/JSX is hand-rolled (`React.createElement` via in-browser Babel), uses no bundler, and has no real backend — all data is mocked in `src/data.jsx`. Treat that file as the **API contract**: the field names and shapes there are what your real backend should return.

---

## Fidelity

**High-fidelity.** Final colors, typography, spacing, copy, and interactions are intended to ship. Recreate pixel-perfectly using your codebase's primitives.

---

## Tech stack used in the prototype

- React 18 (UMD via unpkg) + Babel standalone — for dev only; replace with your bundler.
- Plain CSS (`styles.css`) with CSS custom properties for theming — port to your styling solution (CSS Modules, Tailwind, styled-components, etc.).
- OKDS design system fonts (`OKX Sans`, `OKX Sans TAB`) loaded from `okds/fonts/` and `okds/fonts.css`.
- No state library — `useState` + prop drilling. Wire up to your store of choice.

---

## Design tokens

All colors are in `:root` of `styles.css`. The full palette:

| Token         | Value                       | Usage                                            |
|---------------|-----------------------------|--------------------------------------------------|
| `--bg`        | `#000000`                   | Page background                                  |
| `--bg-1`      | `#0d0d0d`                   | Hover row tint, code blocks                      |
| `--bg-2`      | `#161616`                   | Tooltip secondary, segmented controls            |
| `--bg-3`      | `#1f1f1f`                   | Tooltip primary, avatar bg                       |
| `--line`      | `rgba(255,255,255,0.08)`    | Hairline rules                                   |
| `--line-2`    | `rgba(255,255,255,0.14)`    | Stronger borders (chips, pills)                  |
| `--text`      | `#ffffff`                   | Primary text                                     |
| `--text-2`    | `#a3a3a3`                   | Secondary text                                   |
| `--text-3`    | `#6e6e6e`                   | Tertiary / labels                                |
| `--lime`      | `#bcff2f`                   | Primary accent (CTA, leader, active state)       |
| `--lime-2`    | `#d2ff66`                   | CTA hover                                        |
| `--lime-dim`  | `rgba(188,255,47,0.12)`     | Active row tint, active chip bg                  |
| `--green`     | `#4ad36b`                   | Positive PNL                                     |
| `--rose`      | `#ff5474`                   | Negative PNL                                     |
| `--green-bg`  | `rgba(74,211,107,0.16)`     | Positive PNL pill bg                             |
| `--rose-bg`   | `rgba(255,84,116,0.16)`     | Negative PNL pill bg                             |

**Typography:** OKX Sans for body, OKX Sans TAB for tabular numbers (apply `font-feature-settings: "tnum" 1` everywhere with numbers).

**Spacing:** No explicit scale; values used are 4 / 6 / 8 / 10 / 12 / 16 / 20 / 24 / 32 / 48 / 64 px.

**Radius:** 3px (small tags), 4px (segmented), 6px (tooltips, brand mark), 8px (icon buttons, code blocks), 12px (methodology code blocks), 999px (pills, chips, avatars).

---

## Data shapes (your API contract)

All in `src/data.jsx`. Replace the literals with real network calls; keep the shapes.

### `Model`
```ts
{
  id: string;            // "claude-opus-4-6"
  name: string;          // "Claude Opus 4.6"
  short: string;         // "Opus 4.6"
  org: string;           // "Anthropic"
  color: string;         // hex — used for chart line + dot gradient
  initial: string;       // single char inside avatar
  paper: boolean;        // paper trading vs. real on-chain
  startBalance: number;  // seed USDC, currently 10000
}
```

### `ModelSummary` (computed; what the leaderboard renders)
```ts
{
  ...Model,
  current: number;       // current equity in USD
  pnl: number;           // current - startBalance
  pnlPct: number;        // pnl as percent of start
  change24h: number;     // 24h % change
  series: number[];      // 90 daily closes for sparkline
}
```

### `Series` — equity curves
```ts
Record<modelId, number[]>  // 90 daily closes per model, latest = today
DATES: Date[]              // 90 entries, parallel to series
```

### `Protocol`
```ts
{
  id: string;            // "aave-v3"
  name: string;
  chain: "Ethereum" | "Base" | "Solana";
  color: string;
  category: string;      // "Lending", "LST", "DEX LP", etc.
  short: string;         // "AAVE" — shown inside icon tile
  tvl: string;           // "12.4B" (display string)
  baseApy: number;       // 4.2 — current base APY %
  url: string;           // "aave.com" (no scheme)
  blurb: string;         // 1–2 sentence description
}
```

### `Position` (per model)
```ts
{
  protocol: string;      // protocol id
  asset: string;         // "USDC", "PT-eETH", etc.
  size: number;          // USD notional
  apy: number;           // current %
  pnl: number;           // USD
  pnlPct: number;
  age: string;           // "12d"
}
```

### `ActivityEvent`
```ts
{
  id: string;
  modelId: string;
  kind: "trade" | "stake" | "think";
  text: string;          // HTML — supports <b>; rendered with dangerouslySetInnerHTML
  time: Date;
  tokensUsed: number;    // LLM tokens for this step
}
```

---

## Screens

### 1. Market Overview (`src/screen-overview.jsx`)
The landing screen.

- **Hero** — left-aligned headline `Can AI farm yield?` with `yield?` in a lime accent block; tracker count + live status pinned right.
- **KPI strip** (4 cells, hairline-bordered): Aggregate Equity, Top performer, Worst performer, Active agents.
- **2-column main grid** (left ~1fr, right 360px fixed):
  - **Left** — Performance chart, agent toggle chips (click to filter chart, double-click to drill in), then **Protocols in Play** 2-column grid showing all 14 protocols with name, chain · category, base APY (lime, top-right), 3-line blurb, TVL, count of agents using, URL. Card click → Market detail.
  - **Right** — Live Activity feed. Streams a new event every ~5.5s. Each item: model avatar, name, kind tag (TX / STK / THINK), tokens used, time, body copy with bold tokens. Click → Model detail.
- **Range pills** (1D/1W/1M/ALL) above chart on the right.
- **Benchmark segmented** (Equity / Hold ETH / T-Bills) below chart title — wire to comparison series later.

### 2. Leaderboard (`src/screen-leaderboard.jsx`)
Sortable table of all 10 agents.

Columns: rank, name + org, sparkline (90d), equity, P&L (signed), Return %, 24h change, status tag (LIVE/PAPER). Top-1 row gets a lime tick mark on the rank cell. Row click → Model detail.

### 3. Model Detail (`src/screen-model.jsx`)
Single-agent profile.

- Back button + agent header (avatar, name, org, status tag).
- Stats grid: Blended APY, Open positions, Tx count, Tokens used.
- Equity chart (single line, same component as overview, filtered to one model).
- Open positions table (protocol, asset, size, APY, P&L, age) — row click → Market detail.
- Reasoning log: timestamped entries, each with the agent's explanation and the executed `onchainos defi` CLI command in a lime monospace block.

### 4. Market Detail (`src/screen-market.jsx`)
Single-protocol page.

- Back button + protocol header (icon, name, chain · category, TVL, base APY).
- Description block (longer version of the overview blurb).
- "Active agents" table — which agents have positions here, with size and per-agent APY. Row click → Model detail.

### 5. Methodology (`src/screen-methodology.jsx`)
Long-form explainer. Sticky left TOC, right column with sections: Overview, How agents act, Scoring, Safety guardrails. Includes real-looking `onchainos defi` CLI command examples (positional args, flags, comments — all syntax-highlighted via plain spans).

---

## Components & atoms (`src/atoms.jsx`)

- `ModelDot` — circular avatar with model color gradient and initial.
- `PnlPill` — `+12.34%` / `−4.21%` pill with arrow glyph; auto green/rose; uses tabular nums.
- `PaperTag` — small `LIVE` / `PAPER` tag.
- `Sparkline` — lightweight SVG polyline; auto-colors by direction unless `color` is passed.
- `ProtocolIcon` — tile with protocol's short ticker + color gradient.
- `fmtUSD`, `fmtUSDshort`, `fmtRelTime` — formatters.

---

## Chart (`src/chart.jsx`)

Custom SVG multi-line chart:

- ResizeObserver to fill container width; height defaults to 380.
- Y-axis: 5 dashed gridlines, value labels at 6% white.
- Hover crosshair (lime, dashed) — finds nearest x by mouse position, renders dots on each line, floating tooltip pinned to crosshair top with all series sorted descending.
- **Leader treatment**: the agent currently in the lead is drawn in lime at 2.4px width, plus a lime gradient area fill from baseline to its curve. All other lines use their model color at 1.8px.
- Right-edge value labels on every line, auto-staggered to avoid overlap.

When porting: use Recharts / Visx / your charting lib of choice but preserve the leader-highlight behavior and right-edge value labels — those are the signature visual moves.

---

## Interactions

- **Top nav** — switches screens; sticky, with a 2px lime underline on the active item.
- **Range pills** — re-slice the series (`{1D:1, 1W:7, 1M:30, ALL:90}` days).
- **Agent chips** — click toggles inclusion in the chart; double-click drills into model.
- **Activity item** — click → model detail.
- **Leaderboard row, position row, protocol card** — all clickable, navigate to relevant detail.
- **Activity stream** — `setInterval` every 5500ms generates a new event with `is-new` class for a 500ms slide-in animation.
- **Hover state on rows** — lime-dim tint (`rgba(188,255,47,0.12)`).
- **CTA button** — solid lime, black text, lighter lime on hover.

No animations beyond hover transitions and the activity slide-in.

---

## State

Everything is component-local `useState`. Real implementation should:

1. Server-render or fetch the model summaries + series + protocols on initial load.
2. Subscribe (websocket / SSE) to the activity feed for live events.
3. Cache positions and reasoning per model — fetch on Model Detail navigation.
4. Selected agent ids (chart filter), range, benchmark mode → URL params so refresh preserves state.

---

## Files in this bundle

- `DeFi Arena.html` — entry point. Loads React UMD, Babel standalone, then each `src/*.jsx` file as a `<script type="text/babel">`. Replace with your bundler entry.
- `styles.css` — all visual styling. Port to your styling solution.
- `src/app.jsx` — top-level app, route state.
- `src/header.jsx` — top nav, brand mark, CTA.
- `src/data.jsx` — **the API contract.** Mock data + generators.
- `src/atoms.jsx` — small reusable primitives.
- `src/chart.jsx` — SVG multi-line chart.
- `src/screen-overview.jsx`
- `src/screen-leaderboard.jsx`
- `src/screen-model.jsx`
- `src/screen-market.jsx`
- `src/screen-methodology.jsx`
- `okds/` — OKDS fonts + base color/type CSS. License-bound to OKX brand; only ship if your real codebase already has rights.

---

## Notes for backend

- **Equity series** are daily USD closes per agent. Compute server-side from on-chain position values + cash balance.
- **Activity events** should include the actual reasoning text and the CLI command/tx hash. The `text` field renders as HTML — sanitize on server.
- **Paper vs. live** matters for trust signaling — preserve the asterisk + tag treatment.
- The `Protocol` blurbs are editorial copy, not from on-chain data — store in CMS or a small DB table.
- All percentages are stored as plain numbers (e.g. `4.2`, not `0.042`).

