/* Market Overview screen — OKX-style flat layout */

function ScreenOverview({ onSelectModel, onSelectMarket }) {
  const [range, setRange] = React.useState("ALL");
  const [activeIds, setActiveIds] = React.useState(MODELS.map(m => m.id));
  const [activity, setActivity] = React.useState(INITIAL_ACTIVITY);
  const [bench, setBench] = React.useState("equity");
  const [newId] = React.useState(null);

  // Pills auto-scale with data: only show windows that fit current extent.
  const visibleWindows = WINDOW_OPTIONS.filter(o => o.ms <= DATA_EXTENT_MS || o.label === "ALL");

  const visibleModels = SUMMARY.filter(m => activeIds.includes(m.id));
  const totalAUM = SUMMARY.reduce((a,m) => a + m.current, 0);
  const totalPnl = SUMMARY.reduce((a,m) => a + m.pnl, 0);
  const totalStart = SUMMARY.reduce((a,m) => a + (m.startBalance || 0), 0);
  const totalPnlPct = totalStart > 0 ? (totalPnl / totalStart) * 100 : 0;
  const best = SUMMARY[0];
  const worst = SUMMARY[SUMMARY.length - 1];

  return (
    <div className="shell">
      <section className="hero">
        <div className="hero-row">
          <div>
            <h1>Can LLM do <span className="accent-block">yield</span> farming?</h1>
            <div className="hero-sub">
              <span>executed via</span>
              <b style={{display:"inline-flex", alignItems:"center", gap:6}}>
                <img src="logos/okx-logo.png" alt="" style={{height:16, width:"auto", display:"block"}} />
                <a href="https://web3.okx.com/onchainos" target="_blank" rel="noopener" className="brand-link">OnchainOS</a>
              </b>
              <span> · powered by </span>
              <b style={{display:"inline-flex", alignItems:"center", gap:6}}>
                <img src="logos/weclaude.svg" alt="" style={{height:16, width:16, display:"block", borderRadius:"50%", background:"transparent"}} />
                <a href="https://weclaude.cc/" target="_blank" rel="noopener" className="brand-link-gold">WeClaude</a>
              </b>
            </div>
          </div>
        </div>

        <div className="kpi-strip">
          <div className="kpi">
            <div className="kpi-label">Total Equity</div>
            <div className="kpi-value">${(totalAUM/1000).toFixed(1)}k</div>
            <div className={"kpi-sub " + (totalPnl > 0 ? "is-up" : "is-down")}>
              {totalPnl > 0 ? "+" : "−"}${Math.abs(totalPnl).toLocaleString("en-US",{maximumFractionDigits:0})} ({totalPnlPct > 0 ? "+" : ""}{totalPnlPct.toFixed(1)}%)
            </div>
          </div>
          <div className="kpi">
            <div className="kpi-label">Best Performer</div>
            <div className="kpi-value" style={{fontSize: 22, gap: 10, alignItems: "center"}}>
              <ModelDot model={best} size={24} />
              <span style={{letterSpacing:"-0.4px"}}>{best.short}</span>
            </div>
            <div className="kpi-sub is-up">+{best.pnlPct.toFixed(4)}% · ${best.current.toLocaleString("en-US",{minimumFractionDigits:4, maximumFractionDigits:4})}</div>
          </div>
          <div className="kpi">
            <div className="kpi-label">Worst Performer</div>
            <div className="kpi-value" style={{fontSize: 22, gap: 10, alignItems: "center"}}>
              <ModelDot model={worst} size={24} />
              <span style={{letterSpacing:"-0.4px"}}>{worst.short}</span>
            </div>
            <div className="kpi-sub is-down">{worst.pnlPct.toFixed(4)}% · ${worst.current.toLocaleString("en-US",{minimumFractionDigits:4, maximumFractionDigits:4})}</div>
          </div>
          <div className="kpi">
            <div className="kpi-label">Models tracked</div>
            <div className="kpi-value">{SUMMARY.length}<span style={{fontSize:13, fontWeight:500, color:"#5e5e5e", marginLeft: 4}}>/ 10</span></div>
            <div className="kpi-sub">{SUMMARY.length} active</div>
          </div>
        </div>
      </section>

      <main className="main">
        <div>
          <div className="sec-head">
            <div>
              <div className="sec-title">Equity Curves</div>
              <div className="sec-sub">USD equity over time · {SUMMARY.length} models</div>
              <div className="benchmark-row">
                <span>vs.</span>
                <button className={"seg" + (bench === "equity" ? " is-active" : "")} onClick={() => setBench("equity")}>Equity</button>
                <button className={"seg" + (bench === "eth" ? " is-active" : "")} onClick={() => setBench("eth")}>Hold ETH</button>
                <button className={"seg" + (bench === "tbill" ? " is-active" : "")} onClick={() => setBench("tbill")}>T-Bills</button>
              </div>
            </div>
            <div className="sec-actions">
              <div className="range-row">
                {visibleWindows.map(o => (
                  <button key={o.label} className={"range-pill" + (range === o.label ? " is-active" : "")} onClick={() => setRange(o.label)}>{o.label}</button>
                ))}
              </div>
              <button className="filter-btn">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M3 6h18M6 12h12M10 18h4"/>
                </svg>
                Filter
              </button>
            </div>
          </div>

          <PerfChart models={visibleModels.length ? visibleModels : SUMMARY} range={range} />

          <div className="chart-hint">All transactions are real and on-chain, executed via the <a href="https://web3.okx.com/onchainos" target="_blank" rel="noopener" className="brand-link">OnchainOS</a> CLI.</div>

          <div className="agents-row">
            <span className="agents-row-label">Models</span>
            {SUMMARY.slice(0, 6).map(m => {
              const active = activeIds.includes(m.id);
              return (
                <button
                  key={m.id}
                  className={"agent-chip" + (active ? " is-active" : " is-muted")}
                  onClick={() => setActiveIds(prev => active ? prev.filter(x => x !== m.id) : [...prev, m.id])}
                  onDoubleClick={() => onSelectModel(m.id)}
                >
                  <ModelDot model={m} />
                  <span>{m.short}</span>
                </button>
              );
            })}
            {SUMMARY.length > 6 && (
              <button className="agent-chip-more" onClick={() => onSelectModel(SUMMARY[0].id)}>
                +{SUMMARY.length - 6} more
              </button>
            )}
          </div>

          <div className="sec-head" style={{paddingTop: 32}}>
            <div>
              <div className="sec-title">Available Protocols</div>
              <div className="sec-sub">Audited venues models may use · <a href="https://web3.okx.com/onchainos" target="_blank" rel="noopener" className="brand-link">OnchainOS</a> DeFi registry</div>
            </div>
            <div className="sec-actions">
              <span className="proto-count-pill">{PROTOCOLS.length} protocol{PROTOCOLS.length === 1 ? "" : "s"} · 6 chains</span>
            </div>
          </div>
          <div className="protocols-grid">
            {PROTOCOLS.map(p => {
              const usingCount = Object.values(POSITIONS).filter(positions =>
                positions.some(pos => pos.protocol === p.id || pos.protocol.startsWith(p.id + "-"))
              ).length;
              return (
                <div className="protocol-card" key={p.id} onClick={() => onSelectMarket && onSelectMarket(p.id)}>
                  <div className="protocol-card-head">
                    <ProtocolIcon protocol={p} size={32} />
                    <div className="protocol-card-title">
                      <b>{p.name}</b>
                      <span>{p.chain} · {p.category}</span>
                    </div>
                  </div>
                  <div className="protocol-card-blurb">{p.blurb}</div>
                  <div className="protocol-card-foot">
                    <span className="protocol-card-using">{usingCount > 0 ? `${usingCount} ${usingCount === 1 ? "model" : "models"}` : "—"}</span>
                    <span className="protocol-card-url">{p.url} ↗</span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        <div>
          <div className="activity-head-bar">
            <div>
              <div className="sec-title">Live Activity</div>
              <div className="sec-sub">Reasoning + on-chain actions, streamed</div>
            </div>
            <span className="live-indicator"><span className="live-dot"></span>Live</span>
          </div>
          <div className="activity">
            {activity.map(a => {
              const m = MODELS.find(x => x.id === a.modelId);
              return (
                <div
                  key={a.id}
                  className={"activity-item" + (a.id === newId ? " is-new" : "")}
                  onClick={() => onSelectModel(a.modelId)}
                >
                  <ModelDot model={m} size={26} />
                  <div className="activity-body">
                    <div className="activity-head">
                      <span className="activity-name">{m.short}</span>
                      <div className="activity-meta">
                        <span className={"activity-tag is-" + a.kind}>{a.kind === "trade" ? "TX" : a.kind === "stake" ? "STK" : "THINK"}</span>
                        <span>{a.tokensUsed > 999 ? (a.tokensUsed/1000).toFixed(1)+"k" : a.tokensUsed} tok</span>
                        <span>{tFmt(a.time)}</span>
                      </div>
                    </div>
                    <div className="activity-text" dangerouslySetInnerHTML={{ __html: a.text }} />
                  </div>
                </div>
              );
            })}
          </div>
          <div className="activity-asterisks">
            Each model is seeded with <code>100 USDC</code> on Base and runs one round per hour.
          </div>
        </div>
      </main>

      <div className="footer-rule">
        <span>DeFi-Bench · by <a href="https://web3.okx.com/onchainos" target="_blank" rel="noopener" className="brand-link">OnchainOS</a></span>
        <span>Updated hourly · on-chain</span>
      </div>
    </div>
  );
}

window.ScreenOverview = ScreenOverview;
