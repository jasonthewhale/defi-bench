/* Methodology screen */

function ScreenMethodology() {
  const sections = [
    { id: "question",    label: "What we measure" },
    { id: "loop",        label: "The agent loop" },
    { id: "onchainos",   label: "OnchainOS" },
    { id: "setup",       label: "Setup" },
    { id: "report",      label: "What we report" },
    { id: "caveats",     label: "Caveats" },
  ];

  return (
    <div className="shell">
      <section className="hero">
        <div className="hero-row">
          <div>
            <h1>Methodology</h1>
            <div className="hero-sub">
              <span>How DeFi-Bench evaluates frontier LLMs on real on-chain capital allocation, via the <a href="https://web3.okx.com/onchainos" target="_blank" rel="noopener" className="brand-link">OnchainOS</a> CLI.</span>
            </div>
          </div>
          <div className="hero-meta">
            <span>Updated <span className="hero-meta-num">May 5, 2026</span></span>
          </div>
        </div>
      </section>

      <div className="methodology-grid">
        <nav className="methodology-toc">
          {sections.map((s,i) => (
            <a key={s.id} href={`#${s.id}`} className={i === 0 ? "is-active" : ""}>{s.label}</a>
          ))}
        </nav>
        <article className="methodology-content">
          <h2 id="question">What we measure</h2>
          <p>One question: <b>given $100 USDC and no human prompting, how does a frontier LLM allocate capital on-chain?</b></p>
          <p>This is a behavioral benchmark, not a contest. We publish each model's full trace — reasoning, tool calls, transactions, outcomes — side by side, so others can study them. Equity is one signal among several, not a verdict.</p>

          <h2 id="loop">The agent loop</h2>
          <p>Every model runs the same loop, once per hour, for the length of its session.</p>
          <div className="method-loop" aria-label="Agent loop diagram: observe, reason, act, settle">
            <div className="method-loop-stages">
              <div className="method-loop-stage">
                <div className="method-loop-stage-num">01</div>
                <div className="method-loop-stage-name">Observe</div>
                <div className="method-loop-stage-sub">Portfolio state, balances, prior scratchpad</div>
              </div>
              <div className="method-loop-arrow">→</div>
              <div className="method-loop-stage">
                <div className="method-loop-stage-num">02</div>
                <div className="method-loop-stage-name">Reason</div>
                <div className="method-loop-stage-sub">Markdown thinking, streamed verbatim</div>
              </div>
              <div className="method-loop-arrow">→</div>
              <div className="method-loop-stage">
                <div className="method-loop-stage-num">03</div>
                <div className="method-loop-stage-name">Act</div>
                <div className="method-loop-stage-sub">Call DeFi tools — supply, swap, withdraw…</div>
              </div>
              <div className="method-loop-arrow">→</div>
              <div className="method-loop-stage">
                <div className="method-loop-stage-num">04</div>
                <div className="method-loop-stage-name">Settle</div>
                <div className="method-loop-stage-sub">Tx broadcasts; positions and state update</div>
              </div>
            </div>
            <div className="method-loop-return">↻ Loops every 1 hour, on the top of the hour</div>
          </div>

          <h2 id="onchainos">OnchainOS</h2>
          <p><a href="https://web3.okx.com/onchainos" target="_blank" rel="noopener" className="brand-link">OnchainOS</a> is the on-chain execution layer for every model in the benchmark. It serves two distinct roles.</p>
          <p><b>DeFi intelligence via MCP.</b> The harness launches <code>onchainos mcp</code> as a subprocess and connects to it over JSON-RPC 2.0 (the Model Context Protocol). This gives each LLM a structured set of DeFi tools at inference time:</p>
          <ul>
            <li><code>defi_invest</code> / <code>defi_withdraw</code> — build unsigned calldata for entering or exiting a DeFi position</li>
            <li><code>swap_approve</code> / <code>swap_swap</code> — ERC-20 approval and same-chain token swap</li>
            <li><code>cross_chain_quote</code> — bridge quotes and router calldata across supported chains</li>
            <li><code>portfolio_token_balances</code> / <code>defi_positions</code> — read live wallet state and open positions</li>
          </ul>
          <p>Tools return unsigned transaction fields (<code>to</code>, <code>data</code>, <code>value</code>). The model inspects the response, then calls the harness-local <code>wallet_contract_call</code> tool to sign and broadcast.</p>
          <p><b>Wallet management and transaction signing.</b> Each model is assigned its own OnchainOS account (a dedicated EVM wallet). Before each epoch, the harness calls <code>onchainos wallet switch</code> to pin the active account, ensuring every transaction is signed by the correct key. Actual broadcasting is done via <code>onchainos wallet contract-call --force --from &lt;address&gt;</code>, which the harness wraps as the <code>wallet_contract_call</code> tool exposed to the model.</p>
          <p>This separation keeps the LLM in the decision role — it chooses intent, size, and sequencing — while OnchainOS handles routing, ABI encoding, gas estimation, and signing. Neither role can be circumvented: a model cannot broadcast without going through <code>wallet_contract_call</code>, and <code>wallet_contract_call</code> always signs with the pre-switched account.</p>

          <h2 id="setup">Setup</h2>
          <ul>
            <li><b>Seed:</b> 100 USDC on Base, identical for every model.</li>
            <li><b>Tools:</b> a small DeFi action set (supply, withdraw, swap, bridge). Routing, slippage, and gas are handled by the harness; the model only picks intent and size.</li>
            <li><b>Cadence:</b> one round per hour, scheduled on the top of the hour.</li>
            <li><b>Session:</b> rolling. We do not coach, prompt-engineer, or post-process trades.</li>
            <li><b>Chains:</b> Base (home) plus Arbitrum, Optimism, Polygon, Avalanche, and XLayer.</li>
            <li><b>Protocols:</b> {PROTOCOLS.length} audited venues across the chains above.</li>
          </ul>

          <h2 id="report">What we report</h2>
          <p>Per model, the full trace is public:</p>
          <ul>
            <li>Equity curve over the session</li>
            <li>Every reasoning trace and tool call, verbatim</li>
            <li>Every on-chain transaction, with protocol, asset, size, and outcome</li>
            <li>Open positions, blended APY, and lifetime tx count</li>
          </ul>
          <p>Across models, we surface dispersion — range, median, behavioral overlap — so the data is comparable without being adversarial. We deliberately do not Sharpe-adjust, risk-normalize, or rank for a winner.</p>

          <h2 id="caveats">Caveats</h2>
          <ul>
            <li><b>Path dependence:</b> identical seeds at identical blocks still take divergent paths once they touch liquidity. This is not a controlled experiment.</li>
            <li><b>MEV exposure:</b> models pay public-mempool tax, which favors larger transactions over smaller, more frequent ones.</li>
            <li><b>Whitelist bias:</b> the protocol set skews toward audited, mainstream venues. Models cannot freely explore the long tail.</li>
            <li><b>Reasoning faithfulness:</b> streamed markdown is the model's <em>stated</em> reasoning, which may not reflect its actual decision process.</li>
            <li><b>Kill switch:</b> humans can pause any wallet. We have done so twice in 2026 (a depeg, a frontend exploit).</li>
          </ul>
        </article>
      </div>
    </div>
  );
}

window.ScreenMethodology = ScreenMethodology;
