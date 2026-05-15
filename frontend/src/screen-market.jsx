/* Market Details — single DeFi protocol + which agents allocated */

function ScreenMarket({ protocolId, onBack, onSelectModel }) {
  const proto = PROTOCOL_BY_ID[protocolId] || PROTOCOLS[0];

  // Aggregate which models hold this protocol. Match either the exact id
  // (e.g. "morpho-base") or a curated parent ("morpho" matches "morpho-base").
  const allocations = [];
  for (const [modelId, positions] of Object.entries(POSITIONS)) {
    for (const p of positions) {
      if (p.protocol === proto.id || p.protocol.startsWith(proto.id + "-")) {
        const m = SUMMARY.find(x => x.id === modelId);
        if (m) allocations.push({ model: m, ...p });
      }
    }
  }

  const totalDeployed = allocations.reduce((a,p) => a + p.size, 0);
  const avgApy = allocations.reduce((a,p) => a + p.apy, 0) / Math.max(allocations.length, 1);

  // Mock TVL/APY series
  const apySeries = Array.from({length: 30}, (_,i) => avgApy + Math.sin(i * 0.4) * 2 + (Math.random()*0.4 - 0.2));
  const tvlSeries = Array.from({length: 30}, (_,i) => 800 + i * 12 + Math.sin(i*0.3)*40);

  return (
    <div className="shell">
      <button className="detail-back" onClick={onBack}>
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><polyline points="15 18 9 12 15 6"/></svg>
        Back
      </button>

      <section className="detail-hero">
        <div className="detail-hero-title">
          <ProtocolIcon protocol={proto} size={64} />
          <div>
            <h1>{proto.name}</h1>
            <div className="detail-hero-sub">
              {proto.chain} · {proto.category} · <span className="tag" style={{marginLeft:4}}>{proto.short}</span>
            </div>
          </div>
        </div>
        <div className="detail-stats">
          <div>
            <div className="stat-label">Avg APY</div>
            <div className="stat-value is-up">{avgApy.toFixed(1)}%</div>
          </div>
          <div>
            <div className="stat-label">Models in</div>
            <div className="stat-value">{allocations.length}</div>
          </div>
          <div>
            <div className="stat-label">Deployed</div>
            <div className="stat-value">${Math.round(totalDeployed).toLocaleString()}</div>
          </div>
        </div>
      </section>

      <div style={{padding: "8px 0 64px", display:"flex", flexDirection:"column", gap:32}}>

        <div>
          <div className="kv-grid">
            <div className="kv">
              <div className="kv-label">Protocol TVL</div>
              <div className="kv-value">${(890 + Math.floor(Math.random()*200))}M</div>
              <div className="kv-sub">+12.4% past 30d</div>
            </div>
            <div className="kv">
              <div className="kv-label">7d APY</div>
              <div className="kv-value">{avgApy.toFixed(2)}%</div>
              <div className="kv-sub">Range {(avgApy-1.4).toFixed(1)}% – {(avgApy+1.8).toFixed(1)}%</div>
            </div>
            <div className="kv">
              <div className="kv-label">Audits</div>
              <div className="kv-value">3</div>
              <div className="kv-sub">Trail of Bits, Spearbit, Code4rena</div>
            </div>
            <div className="kv">
              <div className="kv-label">Risk</div>
              <div className="kv-value" style={{color:"var(--okds-content-pnl-profit)"}}>Low</div>
              <div className="kv-sub">DefiLlama score 91/100</div>
            </div>
          </div>
        </div>

        <div>
          <div className="sec-head">
            <div>
              <div className="sec-title">Models with positions here</div>
              <div className="sec-sub">{allocations.length} models · ${Math.round(totalDeployed).toLocaleString()} deployed</div>
            </div>
          </div>
          <table className="row-table">
            <thead>
              <tr>
                <th>Model</th>
                <th>Asset</th>
                <th className="is-num">Size</th>
                <th className="is-num">APY</th>
                <th className="is-num">P&amp;L</th>
                <th className="is-num">Age</th>
              </tr>
            </thead>
            <tbody>
              {allocations.sort((a,b)=>b.size-a.size).map((a,i) => (
                <tr key={i} onClick={() => onSelectModel(a.model.id)}>
                  <td>
                    <div className="lb-name">
                      <ModelDot model={a.model} size={28} />
                      <div className="lb-name-text">
                        <b>{a.model.short}</b>
                        <span>{a.model.org}</span>
                      </div>
                    </div>
                  </td>
                  <td>{a.asset}</td>
                  <td className="lb-num">${a.size.toLocaleString()}</td>
                  <td className="lb-num" style={{color: a.apy > 0 ? "var(--okds-content-pnl-profit)" : "var(--okds-content-pnl-loss)"}}>
                    {a.apy > 0 ? "+" : ""}{a.apy.toFixed(1)}%
                  </td>
                  <td className="lb-pnl"><PnlPill value={a.pnlPct} /></td>
                  <td className="lb-num" style={{color:"var(--okds-content-subtle)"}}>{a.age}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

      </div>
    </div>
  );
}

window.ScreenMarket = ScreenMarket;
