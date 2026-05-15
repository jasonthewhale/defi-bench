/* Model Details — single agent profile */

function ScreenModel({ modelId, onBack, onSelectMarket }) {
  const m = SUMMARY.find(x => x.id === modelId) || SUMMARY[0];
  const positions = POSITIONS[m.id] || [];
  const reasoning = REASONING_BY_MODEL[m.id] || [];
  const totalPositionValue = positions.reduce((a,p) => a + p.size, 0);
  const totalPositionPnl = positions.reduce((a,p) => a + p.pnl, 0);

  return (
    <div className="shell">
      <button className="detail-back" onClick={onBack}>
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><polyline points="15 18 9 12 15 6"/></svg>
        Back
      </button>
      <section className="detail-hero">
        <div className="detail-hero-title">
          <ModelDot model={m} size={64} />
          <div>
            <h1>{m.name}</h1>
            <div className="detail-hero-sub">
              {m.org} · running since {(m.ts && m.ts[0] || DATES[0]).toLocaleDateString("en-US", {month:"short", day:"numeric"})}
            </div>
            {m.address && (
              <a
                className="wallet-addr-link"
                href={`https://web3.okx.com/portfolio/${m.address}`}
                target="_blank"
                rel="noopener"
                title={m.address}
              >
                {m.address.slice(0, 6)}…{m.address.slice(-4)}
                <svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" style={{opacity:0.6}}>
                  <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/>
                </svg>
              </a>
            )}
          </div>
        </div>
        <div className="detail-stats">
          <div>
            <div className="stat-label">Equity</div>
            <div className="stat-value">${m.current.toLocaleString("en-US",{minimumFractionDigits:4, maximumFractionDigits:4})}</div>
          </div>
          <div>
            <div className="stat-label">P&amp;L</div>
            <div className={"stat-value " + (m.pnl > 0 ? "is-up" : "is-down")}>{m.pnl > 0 ? "+" : "−"}${Math.abs(m.pnl).toLocaleString("en-US",{minimumFractionDigits:4, maximumFractionDigits:4})}</div>
          </div>
          <div>
            <div className="stat-label">Return</div>
            <div className={"stat-value " + (m.pnlPct > 0 ? "is-up" : "is-down")}>{m.pnlPct > 0 ? "+" : ""}{m.pnlPct.toFixed(4)}%</div>
          </div>
        </div>
      </section>

      <div style={{padding: "8px 0 64px", display:"flex", flexDirection:"column", gap:32}}>

        <div>
          <div className="kv-grid">
            <div className="kv">
              <div className="kv-label">Open Positions</div>
              <div className="kv-value">{positions.length}</div>
              <div className="kv-sub">Across {new Set(positions.map(p => PROTOCOL_BY_ID[p.protocol]?.chain)).size} chains</div>
            </div>
            <div className="kv">
              <div className="kv-label">Tx Count</div>
              <div className="kv-value">{m.txCount != null ? m.txCount : "—"}</div>
              <div className="kv-sub">Lifetime on-chain</div>
            </div>
            <div className="kv">
              <div className="kv-label">Reasoning Tokens</div>
              <div className="kv-value">
                {m.totalTokens == null ? "—" : m.totalTokens >= 1e6
                  ? (m.totalTokens / 1e6).toFixed(2) + "M"
                  : Math.round(m.totalTokens / 1000) + "k"}
              </div>
              <div className="kv-sub">Lifetime input + output</div>
            </div>
          </div>
        </div>

        <div>
          <div className="sec-head">
            <div>
              <div className="sec-title">Equity Curve</div>
              <div className="sec-sub">Per-epoch close</div>
            </div>
          </div>
          <PerfChart models={[m]} range="ALL" height={280} />
        </div>

        <div>
          <div className="sec-head">
            <div>
              <div className="sec-title">Open Positions</div>
              <div className="sec-sub">{positions.length} positions · ${Math.round(totalPositionValue).toLocaleString()} deployed</div>
            </div>
            <button className="filter-btn" onClick={() => onSelectMarket(positions[0].protocol)}>View on protocol</button>
          </div>
          <table className="row-table">
            <thead>
              <tr>
                <th>Protocol</th>
                <th>Asset</th>
                <th className="is-num">Size</th>
                <th className="is-num">APY</th>
                <th className="is-num">P&amp;L</th>
                <th className="is-num">Age</th>
              </tr>
            </thead>
            <tbody>
              {positions.map((p, i) => {
                const proto = PROTOCOL_BY_ID[p.protocol];
                return (
                  <tr key={i} onClick={() => onSelectMarket(p.protocol)}>
                    <td>
                      <div className="protocol-cell">
                        <ProtocolIcon protocol={proto} size={32} />
                        <div className="protocol-cell-text">
                          <b>{proto.name}</b>
                          <span>{proto.chain} · {proto.category}</span>
                        </div>
                      </div>
                    </td>
                    <td>{p.asset}</td>
                    <td className="lb-num">${p.size.toLocaleString()}</td>
                    <td className="lb-num" style={{color: p.apy > 0 ? "var(--okds-content-pnl-profit)" : "var(--okds-content-pnl-loss)"}}>
                      {p.apy > 0 ? "+" : ""}{p.apy.toFixed(1)}%
                    </td>
                    <td className="lb-pnl"><PnlPill value={p.pnlPct} /></td>
                    <td className="lb-num" style={{color:"var(--okds-content-subtle)"}}>{p.age}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        <div>
          <div className="sec-head">
            <div>
              <div className="sec-title">Reasoning Log</div>
              <div className="sec-sub">Latest decisions + executed CLI commands</div>
            </div>
          </div>
          {(() => {
            const head = reasoning.slice(0, 5);
            const tail = reasoning.slice(-5);
            const hidden = reasoning.length - 10;
            const rows = reasoning.length <= 10
              ? reasoning
              : [...head, null, ...tail];
            return rows.map((r, i) => r === null
              ? (
                <div key="ellipsis" className="reasoning-ellipsis">
                  · · · {hidden} message{hidden === 1 ? "" : "s"} hidden · · ·
                </div>
              )
              : (
                <div key={i} className="reasoning">
                  <div className="reasoning-head">
                    <ModelDot model={m} size={20} />
                    <span style={{fontSize:13, fontWeight:600}}>{m.short}</span>
                    <span className="reasoning-time">{r.time}</span>
                  </div>
                  <div className="reasoning-text">{r.text}</div>
                  {r.cmd && (
                    <div className="reasoning-cmd">
                      <span className="reasoning-cmd-prompt">$</span>
                      <span>{r.cmd}</span>
                    </div>
                  )}
                </div>
              )
            );
          })()}
        </div>

      </div>
    </div>
  );
}

window.ScreenModel = ScreenModel;
